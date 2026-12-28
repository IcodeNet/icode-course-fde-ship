"""Step 5.2: keeping data in the UK. Every resource in the plan keeps its data in one of the firm's UK regions, and so
does every copy of it: a backup in another region, a table's replica, a storage account's second copy. The model
deployment processes prompts in the UK too, and a global service is named for a person to decide.

Everything here reads a recorded plan beside this one. No Terraform, no cloud and no network. Run it with
`python main.py`.
"""

import json
from pathlib import Path
from typing import Any

HERE = Path(__file__).parent

# The firm's regions: Azure's UK South (London) and UK West (Cardiff), and AWS's London region.
UK_REGIONS = frozenset({"uksouth", "ukwest", "eu-west-2"})
# Azure's region pairs for the UK: a geo-redundant storage account keeps its second copy in its region's pair.
PAIRED = {"uksouth": "ukwest", "ukwest": "uksouth"}
# Storage account replication types that keep a second copy in the paired region (G for geo).
GEO_REDUNDANT = frozenset({"GRS", "RAGRS", "GZRS", "RAGZRS"})
# AWS services with no region: their control plane is in one region and they serve the whole world. Whether one may
# hold client data is a decision for a person, recorded by the resource's address.
GLOBAL_TYPES = frozenset(
    {"aws_iam_role", "aws_iam_policy", "aws_cloudfront_distribution", "aws_route53_zone", "aws_route53_record"}
)
# A model deployment lives in its account (cognitive_account_id), which has the location; the deployment's SKU says
# where prompts are processed.
MODEL_DEPLOYMENTS = frozenset({"azurerm_cognitive_deployment"})
# The only SKU names whose prompts Microsoft processes within the account's own Azure geography: Standard and
# Regional Provisioned. Every other type is refused: one that may process prompts anywhere (Global...), anywhere in a
# data zone such as the EU (DataZone...) or in any Azure region (Developer), and any type Microsoft adds later.
IN_GEOGRAPHY = frozenset({"Standard", "ProvisionedManaged"})


def load(name: str) -> dict[str, Any]:
    """A recorded plan beside this one."""
    plan: dict[str, Any] = json.loads((HERE / name).read_text(encoding="utf-8"))
    return plan


def region_name(value: Any) -> str:
    """A region as one word in lower case: Azure's "UK South" and "uksouth" are both "uksouth"."""
    return str(value).replace(" ", "").lower()


def resource_regions(after: dict[str, Any], type_: str) -> list[str]:
    """Every region a resource keeps data in, from its settings after the plan (`after`), own region first, each
    once, through region_name:
    - its own: `region` (AWS) or `location` (Azure), when set;
    - a DynamoDB table's replicas: each `replica`'s `region_name`;
    - an azurerm_storage_account whose `account_replication_type` is in GEO_REDUNDANT: its location's PAIRED region.
    No region at all gives []."""
    found = [region_name(after[key]) for key in ("region", "location") if after.get(key)]
    if type_ == "aws_dynamodb_table":
        found += [region_name(copy["region_name"]) for copy in after.get("replica") or [] if copy.get("region_name")]
    if type_ == "azurerm_storage_account" and after.get("account_replication_type") in GEO_REDUNDANT and found:
        found += [PAIRED[found[0]]] if found[0] in PAIRED else []
    return list(dict.fromkeys(found))


def model_problem(address: str, after: dict[str, Any]) -> str | None:
    """Why a model deployment may process prompts outside the UK, or None. Its SKU is the first `sku` block's
    `name`, compared whole and as written. A deployment with no SKU name gives: "<address> has no deployment type
    (sku), so where prompts are processed is unknown; use Standard." One whose SKU is not in IN_GEOGRAPHY gives:
    "<address> is a <sku> deployment, so prompts may be processed outside the UK; use Standard." """
    skus = after.get("sku") or [{}]
    sku = str(skus[0].get("name") or "")
    if not sku:
        return f"{address} has no deployment type (sku), so where prompts are processed is unknown; use Standard."
    if sku not in IN_GEOGRAPHY:
        return f"{address} is a {sku} deployment, so prompts may be processed outside the UK; use Standard."
    return None


def residency_problems(plan: dict[str, Any], decisions: dict[str, str]) -> list[str]:
    """Where the plan would keep or process data outside the UK. Empty means nowhere.

    For each managed resource the plan leaves in place (not deleted), in the plan's order, each that applies:
    - a model deployment (MODEL_DEPLOYMENTS): its model_problem, if any. Its region is its account's.
    - a global service (GLOBAL_TYPES) with no entry in `decisions` (address to the decision someone recorded):
      "<address> is a global service with no region; record a decision on whether it may hold client data."
    - any other resource with no `region` or `location` of its own, whatever copies it lists: "<address> has no
      region of its own; set its region or location."
    - a DynamoDB table (aws_dynamodb_table) with a `replica` that has no `region_name` (the plan leaves out a value
      not known until apply, and lists it in `after_unknown`): "<address> has a copy whose region is not known until
      apply; set each replica's region_name." once, however many such replicas it has.
    - for each of its regions not in UK_REGIONS: "<address> keeps data in <region>, outside the UK."
    """
    problems = []
    for change in plan.get("resource_changes") or []:
        after = change["change"].get("after")
        if change.get("mode") != "managed" or after is None:
            continue
        address, type_ = change["address"], change["type"]
        if type_ in MODEL_DEPLOYMENTS:
            problem = model_problem(address, after)
            problems += [problem] if problem else []
        elif type_ in GLOBAL_TYPES:
            if address not in decisions:
                problems.append(
                    f"{address} is a global service with no region; record a decision on whether it may hold client "
                    "data."
                )
        else:
            regions = resource_regions(after, type_)
            if not (after.get("region") or after.get("location")):
                problems.append(f"{address} has no region of its own; set its region or location.")
            replicas = (after.get("replica") or []) if type_ == "aws_dynamodb_table" else []
            if any(not copy.get("region_name") for copy in replicas):
                problems.append(
                    f"{address} has a copy whose region is not known until apply; set each replica's region_name."
                )
            problems += [
                f"{address} keeps data in {region}, outside the UK." for region in regions if region not in UK_REGIONS
            ]
    return problems


def demo() -> None:
    """The firm's plan, with the one decision recorded so far."""
    decisions = {"aws_iam_role.intake_task": "Holds no client data: a role is permissions only (IT, 2027-02-03)."}
    for line in residency_problems(load("plan.json"), decisions) or ["Everything stays in the UK."]:
        print(line)


if __name__ == "__main__":
    demo()
