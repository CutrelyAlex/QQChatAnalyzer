"""把关系分析结果压缩为可嵌入离线年鉴的快照，连线只引用图内序号。"""

from collections import Counter


def report_network(stats):
    edges = sorted(stats.get("edges", []), key=lambda edge: -edge["value"])
    degree = Counter(uid for edge in edges for uid in (edge["from"], edge["to"]))
    groups = stats.get("communities", [])
    network = {
        "schema": 2, "available": bool(edges),
        "original_members": stats.get("original_nodes_count", len(degree)),
        "original_connections": stats.get("original_edges_count", len(edges)),
        "connections": len(edges), "communities": len(groups),
        "people": [], "links": [], "focus": [], "highlights": [],
    }
    if not edges:
        return network

    names = {node["id"]: node.get("label") for node in stats["nodes"]}
    strength = stats.get("degree_centrality", {})
    between = stats.get("betweenness_centrality", {})
    center = stats.get("most_popular_user") or {}
    # 综合中心固定排在首位，重名成员仍然有各自独立的序号。
    ranked = sorted(degree, key=lambda uid: (
        uid != center.get("qq"), -degree[uid], -strength.get(uid, 0), uid))
    index = {uid: i for i, uid in enumerate(ranked)}
    people = network["people"]
    group = {uid: i for i, members in enumerate(groups) for uid in members}
    for i, uid in enumerate(ranked):
        label = names.get(uid)
        name = label if label and label != uid else f"成员 {i + 1:02d}"
        people.append({"name": name, "degree": degree[uid], "group": group.get(uid, -1)})

    crossing = Counter()
    for edge in edges:
        a, b = edge["from"], edge["to"]
        network["links"].append([index[a], index[b], round(edge["value"], 2)])
        if a in group and b in group and group[a] != group[b]:
            crossing.update((a, b))

    def highlight(label, ids, detail):
        network["highlights"].append({
            "label": label, "index": index[ids[0]],
            "members": [people[index[uid]]["name"] for uid in ids], "detail": detail,
        })

    core = ranked[0]
    network["center"] = people[0]["name"]
    network["score"] = round(center.get("centrality", 0) * 100)
    highlight("互动核心", [core], f"综合中心度 {network['score']} / 100，连接 {degree[core]} 人")
    if crossing:
        bridge = max(crossing, key=lambda uid: (crossing[uid], between.get(uid, 0)))
        highlight("跨圈连接", [bridge], f"与其他圈子的 {crossing[bridge]} 位群友相连")
    elif any(between.values()):
        bridge = max(ranked, key=lambda uid: between.get(uid, 0))
        highlight("群聊桥梁", [bridge], f"直接连接 {degree[bridge]} 人，最常串起不同成员")
    else:
        highlight("连接最广", [ranked[1] if degree[ranked[1]] > degree[core] else core],
                  f"直接连接了 {max(degree.values())} 位群友")
    pair = edges[0]
    highlight("最强搭档", [pair["from"], pair["to"]], "两人的综合互动权重最高")
    focus = {item["index"] for item in network["highlights"]}
    focus.update(network["links"][0][:2])
    # 默认视图保持在一个可读规模。完整连接仍保留在 links 中，可由页面切换查看。
    while len(focus) < min(12, len(people)):
        for a, b, _ in network["links"]:
            if (a in focus) != (b in focus):
                focus.update((a, b))
                break
        else:
            break
    network["focus"] = sorted(focus)
    return network
