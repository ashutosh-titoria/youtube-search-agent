"""NetworkX-based knowledge graph with typed nodes and JSON persistence.

Tracks relationships between Videos, Channels, Topics, and Regions.
Enables graph traversal queries like "find all channels covering wildlife."
"""
from __future__ import annotations

import json
from pathlib import Path

import networkx as nx
import structlog

from src.models.schemas import VideoCandidate, SubGoal

log = structlog.get_logger()

# YouTube-specific junk tags to filter out before creating Topic nodes
JUNK_TAGS = frozenset({
    "subscribe", "viral", "trending", "shorts", "ytshorts", "reels",
    "like", "share", "comment", "new", "video", "vlog", "blog",
    "2020", "2021", "2022", "2023", "2024", "2025", "2026",
    "hindi", "english", "india", "youtube", "channel", "first",
    "best", "top", "amazing", "incredible", "must watch", "watch",
    "latest", "update", "news", "official", "full", "hd", "4k",
    "free", "live", "ep", "episode", "part", "series",
})


class KnowledgeGraph:
    """Typed directed graph for video/channel/topic/region relationships."""

    def __init__(self, graph_path: str = "knowledge_graph.json"):
        self.graph_path = graph_path
        self.graph: nx.DiGraph = self._load()

    # ── Node/Edge creation ───────────────────────────────────────────

    def add_video(
        self,
        video: VideoCandidate,
        score: float,
        topics: list[str],
    ) -> None:
        """Add a video and its relationships to the graph."""
        vid_node = f"video:{video.video_id}"
        ch_node = f"channel:{video.channel_id}"

        # Video node
        self.graph.add_node(
            vid_node,
            node_type="video",
            title=video.title,
            channel_id=video.channel_id,
            score=score,
        )

        # Channel node (create or update)
        if not self.graph.has_node(ch_node):
            self.graph.add_node(
                ch_node,
                node_type="channel",
                name=video.channel_name,
            )

        # Video → Channel edge
        self.graph.add_edge(vid_node, ch_node, edge_type="published_by")

        # Topic nodes and edges
        for topic_name in topics:
            topic_node = f"topic:{topic_name.lower().strip()}"

            if not self.graph.has_node(topic_node):
                self.graph.add_node(
                    topic_node, node_type="topic", name=topic_name.strip()
                )

            # Video → Topic
            self.graph.add_edge(
                vid_node, topic_node, edge_type="about", confidence=0.8
            )

            # Channel → Topic (covers)
            if self.graph.has_edge(ch_node, topic_node):
                data = self.graph[ch_node][topic_node]
                data["video_count"] = data.get("video_count", 0) + 1
                old_total = data.get("total_score", 0.0)
                old_count = data.get("video_count", 1)
                data["total_score"] = old_total + score
                data["avg_score"] = data["total_score"] / old_count
            else:
                self.graph.add_edge(
                    ch_node,
                    topic_node,
                    edge_type="covers",
                    video_count=1,
                    total_score=score,
                    avg_score=score,
                )

    def add_region(self, channel_id: str, region: str) -> None:
        """Add a region relationship for a channel."""
        ch_node = f"channel:{channel_id}"
        reg_node = f"region:{region.lower().strip()}"

        if not self.graph.has_node(reg_node):
            self.graph.add_node(reg_node, node_type="region", name=region.strip())

        if self.graph.has_node(ch_node):
            self.graph.add_edge(ch_node, reg_node, edge_type="located_in")

    # ── Topic extraction (zero-cost, no LLM) ────────────────────────

    @staticmethod
    def extract_topics(
        video: VideoCandidate,
        sub_goals: list[SubGoal] | None = None,
    ) -> list[str]:
        """Extract meaningful topics from video metadata and planner sub-goals.

        Sources:
        1. Video tags (filtered for quality)
        2. Sub-goal aspects and descriptions
        3. Title heuristics (kept simple)
        """
        topics: set[str] = set()

        # Source 1: Video tags (filtered)
        for tag in video.tags:
            tag_clean = tag.strip().lower()
            if len(tag_clean) > 2 and tag_clean not in JUNK_TAGS:
                topics.add(tag_clean)

        # Source 2: Sub-goals from planner
        if sub_goals:
            for sg in sub_goals:
                if sg.aspect and len(sg.aspect) > 2:
                    topics.add(sg.aspect.lower().strip())

        # Cap at 10 topics per video to avoid graph bloat
        return list(topics)[:10]

    # ── Query methods ────────────────────────────────────────────────

    def get_channels_for_topic(self, topic: str) -> list[str]:
        """Find channels that cover a topic (via 'covers' edges)."""
        topic_node = f"topic:{topic.lower().strip()}"
        if not self.graph.has_node(topic_node):
            # Fuzzy match: check if any topic node contains the query
            matches = [
                n for n in self.graph.nodes()
                if n.startswith("topic:") and topic.lower() in n
            ]
            if not matches:
                return []
            topic_node = matches[0]

        channels = []
        for predecessor in self.graph.predecessors(topic_node):
            if self.graph.nodes[predecessor].get("node_type") == "channel":
                edge_data = self.graph[predecessor][topic_node]
                if edge_data.get("edge_type") == "covers":
                    channels.append(self.graph.nodes[predecessor].get("name", predecessor))

        return channels

    def get_topics_for_channel(self, channel_id: str) -> list[str]:
        """Find topics a channel covers."""
        ch_node = f"channel:{channel_id}"
        if not self.graph.has_node(ch_node):
            return []

        topics = []
        for successor in self.graph.successors(ch_node):
            if self.graph.nodes[successor].get("node_type") == "topic":
                topics.append(self.graph.nodes[successor].get("name", successor))
        return topics

    def get_related_topics(self, topic: str) -> list[str]:
        """Two-hop traversal: topic → videos about topic → other topics those videos cover."""
        topic_node = f"topic:{topic.lower().strip()}"
        if not self.graph.has_node(topic_node):
            # Fuzzy match
            matches = [
                n for n in self.graph.nodes()
                if n.startswith("topic:") and topic.lower() in n
            ]
            if not matches:
                return []
            topic_node = matches[0]

        related: dict[str, int] = {}

        # Find videos about this topic
        for predecessor in self.graph.predecessors(topic_node):
            if self.graph.nodes[predecessor].get("node_type") != "video":
                continue
            # Find other topics these videos are about
            for successor in self.graph.successors(predecessor):
                if (
                    successor != topic_node
                    and self.graph.nodes[successor].get("node_type") == "topic"
                ):
                    name = self.graph.nodes[successor].get("name", successor)
                    related[name] = related.get(name, 0) + 1

        # Sort by frequency
        return [t for t, _ in sorted(related.items(), key=lambda x: -x[1])]

    def get_stats(self) -> dict:
        """Return graph statistics."""
        node_types: dict[str, int] = {}
        for _, data in self.graph.nodes(data=True):
            nt = data.get("node_type", "unknown")
            node_types[nt] = node_types.get(nt, 0) + 1
        return {
            "total_nodes": self.graph.number_of_nodes(),
            "total_edges": self.graph.number_of_edges(),
            "node_types": node_types,
        }

    # ── Pruning ──────────────────────────────────────────────────────

    def prune(self, min_score: float = 4.0) -> int:
        """Remove low-value video nodes and disconnected components.

        Returns the number of nodes removed.
        """
        to_remove = []
        for node, data in self.graph.nodes(data=True):
            if data.get("node_type") == "video" and data.get("score", 10) < min_score:
                to_remove.append(node)

        self.graph.remove_nodes_from(to_remove)

        # Remove isolated nodes (no edges)
        isolated = list(nx.isolates(self.graph))
        self.graph.remove_nodes_from(isolated)

        removed = len(to_remove) + len(isolated)
        if removed:
            self._save()
            log.info("graph.pruned", removed=removed)
        return removed

    # ── Batch operations ─────────────────────────────────────────────

    def merge_from_search(
        self,
        videos: list[VideoCandidate],
        scores: dict[str, float],
        sub_goals: list[SubGoal] | None = None,
    ) -> None:
        """Batch-add all videos from a search iteration. Saves once at the end."""
        for video in videos:
            score = scores.get(video.video_id, 0.0)
            if isinstance(score, (int, float)):
                score_val = float(score)
            else:
                # It's a VideoScore object
                score_val = float(getattr(score, "overall", 0.0))

            topics = self.extract_topics(video, sub_goals)
            self.add_video(video, score_val, topics)

        self._save()
        stats = self.get_stats()
        log.info("graph.merged", **stats)

    # ── Persistence ──────────────────────────────────────────────────

    def _save(self) -> None:
        """Serialize graph to JSON file."""
        try:
            data = nx.node_link_data(self.graph, edges="edges")
            Path(self.graph_path).write_text(json.dumps(data, indent=2))
        except Exception as e:
            log.warning("graph.save_failed", error=str(e))

    def _load(self) -> nx.DiGraph:
        """Load graph from JSON file, or return empty DiGraph."""
        path = Path(self.graph_path)
        if not path.exists():
            return nx.DiGraph()
        try:
            data = json.loads(path.read_text())
            return nx.node_link_graph(data, edges="edges")
        except Exception as e:
            log.warning("graph.load_failed", error=str(e))
            return nx.DiGraph()