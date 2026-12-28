"""Step 5.1: reading a Terraform plan. Terraform says what it will create, change and destroy before it does any of
it; this step reads that plan as data and refuses one that would destroy a database.

Everything here reads recorded plans beside this one: the JSON that `terraform show -json` prints. No Terraform, no
cloud and no network. Run it with `python main.py`.
"""

import json
from pathlib import Path
from typing import Any

HERE = Path(__file__).parent

# The kinds of change a plan can make, in the order `changes` lists them. A replace destroys the object and creates a
# new one; Terraform's JSON writes it as two actions, delete and create, in either order.
KINDS = ("create", "update", "replace", "delete")
# The resource types that hold the firm's data in a database: destroying one loses the data in it.
DATABASES = frozenset({"aws_db_instance", "aws_rds_cluster", "azurerm_postgresql_flexible_server"})
# The setting that makes a new database restored from backups to a point in time. Written into the live database's
# resource, it forces Terraform to replace that database with the restored one.
RESTORE = "restore_to_point_in_time"


def load(name: str) -> dict[str, Any]:
    """A recorded plan beside this one."""
    plan: dict[str, Any] = json.loads((HERE / name).read_text(encoding="utf-8"))
    return plan


def kind(actions: list[str]) -> str:
    """The kind of one resource's change, from its `change.actions` list in the plan.

    ["create"], ["update"], ["delete"], ["read"] and ["no-op"] are their own one word. ["delete", "create"] and
    ["create", "delete"] are both "replace": the object is destroyed and a new one is made. Any other list raises
    ValueError("Unknown actions: <the list>")."""
    single = {"create", "update", "delete", "read", "no-op"}
    if len(actions) == 1 and actions[0] in single:
        return actions[0]
    if sorted(actions) == ["create", "delete"]:
        return "replace"
    raise ValueError(f"Unknown actions: {actions}")


def changes(plan: dict[str, Any]) -> dict[str, list[str]]:
    """The addresses of the managed resources the plan changes, by kind: a key for each of KINDS, in that order,
    each with its addresses in the plan's order (an empty list when there are none). A data source (`mode` "data",
    which Terraform only reads) and a resource with nothing to do ("no-op") are left out."""
    found: dict[str, list[str]] = {name: [] for name in KINDS}
    for change in plan.get("resource_changes") or []:
        if change.get("mode") != "managed":
            continue
        what = kind(change["change"]["actions"])
        if what in found:
            found[what].append(change["address"])
    return found


def variables(plan: dict[str, Any]) -> dict[str, Any]:
    """The plan's input variables by name: each one's `value` from the plan's `variables` map."""
    return {name: entry.get("value") for name, entry in (plan.get("variables") or {}).items()}


def destroy_problems(plan: dict[str, Any]) -> list[str]:
    """Why the plan must not be applied, because it destroys a database. Empty means it does not.

    For each managed resource of a type in DATABASES, in the plan's order:
    - a delete: "<address> would be destroyed, and the data in it with it."
    - a replace forced by RESTORE, that is one of its `replace_paths` starts with RESTORE (a point-in-time restore
      written into the live database, or a change to a setting inside that block): "<address> would be
      destroyed and replaced by a new database restored from its backups, losing everything written since the
      restore time; restore into a new instance instead."
    - any other replace: "<address> would be destroyed and created again, empty, because <paths> cannot change in
      place.", where <paths> are the change's `replace_paths`, each path's parts joined by "." and the paths by
      ", "; with no replace_paths: "<address> would be destroyed and created again, empty."
    """
    problems = []
    for change in plan.get("resource_changes") or []:
        if change.get("mode") != "managed" or change.get("type") not in DATABASES:
            continue
        what = kind(change["change"]["actions"])
        address = change["address"]
        if what == "delete":
            problems.append(f"{address} would be destroyed, and the data in it with it.")
        elif what == "replace" and any(path[:1] == [RESTORE] for path in change["change"].get("replace_paths") or []):
            problems.append(
                f"{address} would be destroyed and replaced by a new database restored from its backups, losing "
                "everything written since the restore time; restore into a new instance instead."
            )
        elif what == "replace":
            paths = ", ".join(
                ".".join(str(part) for part in path) for path in change["change"].get("replace_paths") or []
            )
            reason = f", because {paths} cannot change in place" if paths else ""
            problems.append(f"{address} would be destroyed and created again, empty{reason}.")
    return problems


def demo() -> None:
    """The firm's two recorded plans: the week's network change, and an attempt to restore the database."""
    for name in ("plan.json", "plan-restore.json"):
        plan = load(name)
        found = changes(plan)
        print(f"{name}: " + ", ".join(f"{len(found[what])} to {what}" for what in KINDS))
        print("  Variables:", variables(plan))
        for line in destroy_problems(plan) or ["Nothing that holds data is destroyed."]:
            print(" ", line)


if __name__ == "__main__":
    demo()
