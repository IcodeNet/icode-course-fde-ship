"""Step 5.4: what the service may reach. The service's outbound traffic goes to three hosts, named one by one: its
database, its secret store and the model in the UK. The plan's firewall allows only those names, its outbound rules
open only HTTPS, and the service's own recorded calls are checked against the same list.

Everything here reads recorded files beside this one. No Terraform, no cloud and no network. Run it with
`python main.py`.
"""

import json
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

HERE = Path(__file__).parent

# The egress allow-list: every host the service may call, by its full name, and why. The database is on the firm's
# own network (an invented host); the secret store is AWS Secrets Manager's endpoint in London; the model is the firm's
# Azure OpenAI account in UK South, whose endpoint is https://<its name>.openai.azure.com (the name is invented).
ALLOW = {
    "db.acme-law.example": "the intake database",
    "secretsmanager.eu-west-2.amazonaws.com": "the secret store, AWS Secrets Manager in London",
    "acme-law-uksouth.openai.azure.com": "the model, Azure OpenAI in UK South",
}
# The one port the service's outbound rules may open to an address range: 443, HTTPS. The firewall then decides by name.
HTTPS_PORT = 443


def load(name: str) -> Any:
    """A recorded file beside this one."""
    return json.loads((HERE / name).read_text(encoding="utf-8"))


def host_of(url: str) -> str:
    """The host a URL (or a bare host) names, as DNS compares names: in lower case, without a port, a user name or a
    trailing dot. "" when there is none."""
    parts = urlsplit(url if "//" in url else f"//{url}")
    return (parts.hostname or "").rstrip(".")


def in_plan(plan: dict[str, Any], type_: str) -> list[tuple[str, dict[str, Any]]]:
    """(address, settings after the plan) for each managed resource of `type_` the plan leaves in place."""
    return [
        (change["address"], change["change"]["after"])
        for change in plan.get("resource_changes") or []
        if change.get("mode") == "managed" and change.get("type") == type_ and change["change"].get("after") is not None
    ]


def domain_list(after: dict[str, Any]) -> dict[str, Any]:
    """An aws_networkfirewall_rule_group's domain list: rule_group, then rules_source, then rules_source_list (each a
    block, so a list of one), or {} when it has none."""
    for group in after.get("rule_group") or []:
        for source in group.get("rules_source") or []:
            for found in source.get("rules_source_list") or []:
                return dict(found)
    return {}


def allow_list_problems(plan: dict[str, Any]) -> list[str]:
    """What the plan's domain-list firewall rules (aws_networkfirewall_rule_group) allow beyond ALLOW. For each rule
    group with a domain list, in the plan's order:
    - `generated_rules_type` is not "ALLOWLIST": "<address> is a <type>, not an allow-list: everything it does not
      name gets through."
    - "TLS_SNI" is not in `target_types`: "<address> does not check HTTPS by its server name (TLS_SNI)."
    - "HTTP_HOST" is in `target_types`: "<address> also allows plain HTTP to its hosts (HTTP_HOST); the service sends
      HTTPS only."
    - for each target, in order, the first that applies:
      - it starts with "." or holds "*": "<address> allows <target>, a wildcard that matches every name under it."
      - its host (host_of) is not in ALLOW: "<address> allows <target>, which is not on the firm's list."
    No rule group with a domain list at all: "The plan has no allow-list for the service's outbound traffic."
    """
    problems = []
    groups = [(address, domain_list(after)) for address, after in in_plan(plan, "aws_networkfirewall_rule_group")]
    groups = [(address, found) for address, found in groups if found]
    if not groups:
        return ["The plan has no allow-list for the service's outbound traffic."]
    for address, found in groups:
        kind = found.get("generated_rules_type")
        if kind != "ALLOWLIST":
            problems.append(f"{address} is a {kind}, not an allow-list: everything it does not name gets through.")
        if "TLS_SNI" not in (found.get("target_types") or []):
            problems.append(f"{address} does not check HTTPS by its server name (TLS_SNI).")
        if "HTTP_HOST" in (found.get("target_types") or []):
            problems.append(f"{address} also allows plain HTTP to its hosts (HTTP_HOST); the service sends HTTPS only.")
        for target in found.get("targets") or []:
            if target.startswith(".") or "*" in target:
                problems.append(f"{address} allows {target}, a wildcard that matches every name under it.")
            elif host_of(target) not in ALLOW:
                problems.append(f"{address} allows {target}, which is not on the firm's list.")
    return problems


def egress_problems(plan: dict[str, Any]) -> list[str]:
    """What the plan's outbound rules (aws_vpc_security_group_egress_rule) open beyond HTTPS. For each rule with an
    address range (`cidr_ipv4` or `cidr_ipv6`), in the plan's order, the first that applies:
    - `ip_protocol` "-1" (every protocol and port): "<address> lets the service send to <cidr> on every port; open
      port 443 only."
    - a protocol other than TCP ("tcp" or its number, "6"), whose ports are not read (UDP on 443 is not HTTPS, and a
      protocol such as GRE, "47", has no ports): "<address> lets the service send <protocol> to <cidr>; send TCP on
      port 443 only."
    - TCP on a port range that is not HTTPS_PORT alone: "<address> lets the service send to <cidr> on <what>; open
      port 443 only.", where <what> is "port N" or "ports N to M".
    A rule to another security group (such as the database's, on 5432) has no range here and is not checked."""
    problems = []
    for address, rule in in_plan(plan, "aws_vpc_security_group_egress_rule"):
        cidr = rule.get("cidr_ipv4") or rule.get("cidr_ipv6")
        if not cidr:
            continue
        protocol = str(rule.get("ip_protocol")).lower()
        if protocol == "-1":
            what = "every port"
        elif protocol not in ("tcp", "6"):
            problems.append(f"{address} lets the service send {protocol} to {cidr}; send TCP on port 443 only.")
            continue
        else:
            low, high = int(rule["from_port"]), int(rule["to_port"])
            if low == high == HTTPS_PORT:
                continue
            what = f"port {low}" if low == high else f"ports {low} to {high}"
        problems.append(f"{address} lets the service send to {cidr} on {what}; open port 443 only.")
    return problems


def call_problems(calls: list[str]) -> list[str]:
    """What the service's own recorded outbound calls (URLs, in the order it made them) did beyond ALLOW, once for
    each URL, in order, the first that applies:
    - not https: "The service called <url> without TLS."
    - its host (host_of) is not in ALLOW, compared whole (a name that only ends with an allowed one is another
      name): "The service called <host>, which is not on the allow-list."
    """
    problems = []
    for url in dict.fromkeys(calls):
        host = host_of(url)
        if urlsplit(url).scheme.lower() != "https":
            problems.append(f"The service called {url} without TLS.")
        elif host not in ALLOW:
            problems.append(f"The service called {host}, which is not on the allow-list.")
    return problems


def demo() -> None:
    """The firm's plan, then a day of the service's recorded calls."""
    plan = load("plan.json")
    for line in allow_list_problems(plan) + egress_problems(plan) or ["The plan allows only the firm's three hosts."]:
        print(line)
    for line in call_problems(load("calls.json")["calls"]) or ["Every call went to an allowed host."]:
        print(line)


if __name__ == "__main__":
    demo()
