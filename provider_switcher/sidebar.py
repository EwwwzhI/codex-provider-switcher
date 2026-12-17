"""Project and chat navigation. The catalog remains unchanged by UI grouping."""
from __future__ import annotations

import datetime as dt

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QTreeWidgetItem

from .widgets import ROLE

RECENT_LIMIT = 5


def timestamp(row):
    if not row["updated_at"]:
        return "未记录"
    return dt.datetime.fromtimestamp(row["updated_at"] / 1000).strftime("%Y-%m-%d %H:%M")


def search_key(row):
    parts = [row[k] for k in ("id", "name", "cwd", "project_name", "model", "provider")]
    if row["project_id"] is None:
        parts.append("聊天")
    return " ".join(str(part) for part in parts).casefold()


def section(tree, title):
    item = QTreeWidgetItem(tree, [title])
    item.setData(0, ROLE + 2, "section")
    item.setFlags(Qt.ItemFlag.NoItemFlags)


def session_item(row, checked, today):
    title = " ".join(row["name"].split())
    item = QTreeWidgetItem([title])
    if title != row["name"]:
        item.setData(0, ROLE + 4, row["name"])
    item.setData(0, ROLE, row["id"])
    date = timestamp(row)
    stamp = date[-5:] if date.startswith(today) else date[5:10].replace("-", "/")
    markers = [row["error"], "归档" if row["archived"] else "", "子会话" if row["is_agent"] else ""]
    status = " · ".join(filter(None, markers))
    item.setData(0, ROLE + 1, (row["provider"], stamp, status, row["error"]))
    info = " · ".join(filter(None, [status, row["provider"], row["model"], date]))
    item.setData(0, Qt.ItemDataRole.AccessibleDescriptionRole, info)
    item.setToolTip(0, f"{info}\n{row['id']}")
    if row["error"]:
        item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsUserCheckable)
    else:
        item.setCheckState(0, Qt.CheckState.Checked if row["id"] in checked else Qt.CheckState.Unchecked)
    return item


def parent_links(rows):
    """Keep visible parent/child pairs within a group. Break cycles without recursion."""
    by_id = {row["id"]: row for row in rows}
    links = {row["id"]: row["parent_id"] for row in rows
             if row["parent_id"] in by_id and by_id[row["parent_id"]]["project_id"] == row["project_id"]}
    visited = set()
    for row in rows:
        cursor = row["id"]
        path = set()
        while cursor in links and cursor not in visited:
            if cursor in path:
                del links[cursor]
                break
            path.add(cursor)
            cursor = links[cursor]
        visited.update(path)
    return links


def populate_tree(tree, projects, rows, checked, scope, filtering, expanded, current_id, full_projects,
                  *, hide_empty=False):
    # Only the stable project ID determines membership. A project can itself be called “聊天”.
    today = dt.date.today().isoformat()
    by_project = {}
    chats = []
    for row in rows:
        pid = row["project_id"]
        if pid is None:
            chats.append(row)
        else:
            by_project.setdefault(pid, []).append(row)
    folders = {project["id"]: project["name"] for project in projects
               if not (filtering or hide_empty) or project["id"] in by_project}
    for pid, members in by_project.items():
        folders.setdefault(pid, members[0]["project_name"])
    groups = {}
    project_checks = {}
    if scope != "chat" and folders:
        if scope == "all":
            section(tree, "项目")
        for pid, title in folders.items():
            members = by_project.get(pid, [])
            folder = QTreeWidgetItem(tree, [title])
            folder.setData(0, ROLE + 1, len(members))
            folder.setData(0, ROLE + 2, "folder")
            folder.setData(0, ROLE + 3, pid)
            # Capture membership before the overview trims older sessions.
            eligible = {row["id"] for row in members if not row["error"]}
            project_checks[pid] = (folder, eligible)
            flags = Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
            if eligible:
                flags |= Qt.ItemFlag.ItemIsUserCheckable
            folder.setFlags(flags)
            folder.setToolTip(0, f"{title} · {len(members)} 个会话\n当前筛选下可勾选 {len(eligible)} 个，包含未展开的会话")
            groups[pid] = folder
    if scope != "project" and chats:
        if scope == "all":
            section(tree, "聊天")
        groups[None] = tree.invisibleRootItem()

    # Keep other projects reachable in the overview. Never split a parent/agent
    # hierarchy, and always search the complete catalog, including older entries.
    limited = {}
    if scope == "all" and not filtering:
        for pid, members in by_project.items():
            if len(members) > RECENT_LIMIT and not any(row["is_agent"] for row in members):
                limited[pid] = len(members)
                if pid not in full_projects:
                    by_project[pid] = members[:RECENT_LIMIT]
        rows = [r for group_rows in by_project.values() for r in group_rows] + chats
    items = {row["id"]: session_item(row, checked, today) for row in rows}
    links = parent_links(rows)
    for row in rows:
        tid = row["id"]
        parent = items[links[tid]] if tid in links else groups[row["project_id"]]
        parent.addChild(items[tid])
    for parent in set(links.values()):
        items[parent].setExpanded(True)
    for pid, count in limited.items():
        text = f"仅显示最近 {RECENT_LIMIT} 条" if pid in full_projects else f"显示全部 {count} 条"
        more = QTreeWidgetItem(groups[pid], [text])
        more.setData(0, ROLE + 2, "more")
        more.setData(0, ROLE + 3, pid)
        more.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)

    first = None
    opened = False
    for pid, group in groups.items():
        if pid is None:
            if not first and chats:
                first = next((items[r["id"]] for r in chats if r["id"] not in links), None)
            continue
        if not group.childCount():
            continue
        default = not opened or any(r["id"] == current_id for r in by_project[pid])
        group.setExpanded(filtering or expanded.get(pid, default))
        if group.isExpanded():
            opened = True
            if first is None:
                first = group.child(0)
    chosen = items.get(current_id)
    if chosen and not filtering:
        ancestor = chosen.parent()
        while ancestor:
            if not ancestor.isExpanded():
                chosen = None
                break
            ancestor = ancestor.parent()
    return items, chosen or first, bool(groups), project_checks
