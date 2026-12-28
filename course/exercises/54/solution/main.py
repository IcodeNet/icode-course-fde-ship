"""Step 5.3: a private network. Nothing in the plan has a public address; no inbound rule lets in every address; the
firm's offices and VPN are the only way in, on the service's one port; and the document store answers only through
the firm's own private network.

Everything here reads a recorded plan beside this one, with the standard library's ipaddress. No Terraform, no
cloud and no network. Run it with `python main.py`.
"""

import ipaddress
import json
from pathlib import Path
from typing import Any

HERE = Path(__file__).parent

Network = ipaddress.IPv4Network | ipaddress.IPv6Network

# The only networks that may reach the service: the firm's two offices (on addresses kept for documentation, so
# invented) and the address range its VPN gives a member of staff working away from the office.
WAY_IN = {
    "198.51.100.0/27": "the Leicester office",
    "203.0.113.16/28": "the Nottingham office",
    "10.8.0.0/16": "the firm's VPN",
}
# The one port the service answers on from outside its network: 443, HTTPS.
SERVICE_PORT = 443
# The last port number there is: ports run from 0 to 65535.
LAST_PORT = 65535
# Settings that give a resource a public address when they are true.
PUBLIC_SETTINGS = {
    "aws_db_instance": "publicly_accessible",
    "aws_instance": "associate_public_ip_address",
    "aws_subnet": "map_public_ip_on_launch",
}
# Resources that are a public address, or a way in from the internet, by being there at all.
PUBLIC_TYPES = frozenset({"aws_eip", "aws_internet_gateway"})
# The four settings of an S3 bucket's public access block. All four true means no ACL or policy can make it public.
BLOCK_SETTINGS = ("block_public_acls", "block_public_policy", "ignore_public_acls", "restrict_public_buckets")
# The firm's VPC endpoint for S3: the private door from its network to the document store.
VPC_ENDPOINT = "vpce-0a1b2c3d4e5f60718"


def load(name: str) -> dict[str, Any]:
    """A recorded plan beside this one."""
    plan: dict[str, Any] = json.loads((HERE / name).read_text(encoding="utf-8"))
    return plan


def in_plan(plan: dict[str, Any], *types: str) -> list[tuple[str, str, dict[str, Any]]]:
    """(address, type, settings after the plan) for each managed resource of one of `types` that the plan leaves in
    place, in the plan's order. The type is the plan's own `type`: an address can hold dots in its index, as in
    aws_instance.service["intake.example"]."""
    return [
        (change["address"], change["type"], change["change"]["after"])
        for change in plan.get("resource_changes") or []
        if change.get("mode") == "managed" and change.get("type") in types and change["change"].get("after") is not None
    ]


def ports(rule: dict[str, Any]) -> range:
    """The ports a TCP or every-protocol security group rule opens; ingress_problems never asks it about another
    protocol, whose `from_port` and `to_port` may be missing or mean something else (ICMP's message type and code).
    `ip_protocol` "-1" means every protocol, so every port, 0 to LAST_PORT; otherwise `from_port` to `to_port`, both
    included. A TCP rule whose ports are missing is not handled: a port that is not known until apply (taken from
    another resource, say) is left out of the plan's `after` or set to null, and marked in `after_unknown`."""
    if str(rule.get("ip_protocol")) == "-1":
        return range(0, LAST_PORT + 1)
    return range(int(rule["from_port"]), int(rule["to_port"]) + 1)


def way_in(cidr: str) -> str | None:
    """Which of WAY_IN a source range lies inside (its description), or None. An IPv6 range is never inside an IPv4
    one; a range with host bits set (10.8.1.7/16) is read as its network."""
    source = ipaddress.ip_network(cidr, strict=False)
    for allowed, name in WAY_IN.items():
        network = ipaddress.ip_network(allowed)
        if source.version == network.version and source.subnet_of(network):  # type: ignore[arg-type]
            return name
    return None


def ingress_problems(plan: dict[str, Any]) -> list[str]:
    """What the plan's inbound rules (aws_vpc_security_group_ingress_rule) let in that they must not. For each rule
    with an address range (`cidr_ipv4` or `cidr_ipv6`), in the plan's order, the first that applies:
    - a range of every address (a prefix length of 0, 0.0.0.0/0 or ::/0): "<address> lets in every address
      (<cidr>)."
    - a range not inside WAY_IN (way_in): "<address> lets in <cidr>, which is not the firm's offices or its VPN."
    - a protocol (`ip_protocol`, in any case) other than "-1" (every protocol) and TCP ("tcp" or its number, "6"),
      whose ports are not read (UDP on 443 is not HTTPS, ICMP's ports are a message type and code, and a protocol
      such as GRE, "47", has none): "<address> lets in <protocol> from <who>; let in TCP on port 443 only.", where
      <who> is way_in's name and <protocol> is the protocol in lower case ("udp"), "protocol <number>" for one
      written as a number ("protocol 47"), or "no protocol" when the rule has none.
    - ports (the ports function) other than SERVICE_PORT alone: "<address> opens <what> to <who>; open port 443
      only.", where <what> is "every port" for all of them, "port N" for one, or "ports N to M".
    A rule from another security group (`referenced_security_group_id`) or a prefix list has no range here, and is
    not checked: it lets in only what is already inside the firm's network."""
    problems = []
    for address, _, rule in in_plan(plan, "aws_vpc_security_group_ingress_rule"):
        cidr = rule.get("cidr_ipv4") or rule.get("cidr_ipv6")
        if not cidr:
            continue
        if ipaddress.ip_network(cidr, strict=False).prefixlen == 0:
            problems.append(f"{address} lets in every address ({cidr}).")
            continue
        who = way_in(cidr)
        if who is None:
            problems.append(f"{address} lets in {cidr}, which is not the firm's offices or its VPN.")
            continue
        protocol = str(rule.get("ip_protocol")).lower()
        if protocol not in ("-1", "tcp", "6"):
            if rule.get("ip_protocol") in (None, ""):
                protocol = "no protocol"
            elif protocol.isdigit():
                protocol = f"protocol {protocol}"
            problems.append(f"{address} lets in {protocol} from {who}; let in TCP on port 443 only.")
            continue
        opened = ports(rule)
        if opened != range(SERVICE_PORT, SERVICE_PORT + 1):
            if opened == range(0, LAST_PORT + 1):
                what = "every port"
            elif len(opened) == 1:
                what = f"port {opened[0]}"
            else:
                what = f"ports {opened[0]} to {opened[-1]}"
            problems.append(f"{address} opens {what} to {who}; open port 443 only.")
    return problems


def denies_all_but_endpoint(policy: str, bucket: str) -> bool:
    """True when an S3 bucket policy (JSON text) has a statement that denies every action (s3:*) to every principal
    ("*"), on the bucket and every object in it (Resource holds arn:aws:s3:::<bucket> and arn:aws:s3:::<bucket>/*),
    unless the request comes through VPC_ENDPOINT. Its Condition must be exactly StringNotEquals aws:SourceVpce:
    any other condition is ANDed with it, so it would narrow the Deny and let more requests through."""
    document = json.loads(policy)
    statements = document.get("Statement") or []
    wanted = {f"arn:aws:s3:::{bucket}", f"arn:aws:s3:::{bucket}/*"}
    for statement in statements if isinstance(statements, list) else [statements]:
        resources = statement.get("Resource") or []
        named = {resources} if isinstance(resources, str) else set(resources)
        if (
            statement.get("Effect") == "Deny"
            and statement.get("Principal") == "*"
            and statement.get("Action") in ("s3:*", ["s3:*"])
            and wanted <= named
            and statement.get("Condition") == {"StringNotEquals": {"aws:SourceVpce": VPC_ENDPOINT}}
        ):
            return True
    return False


def exposure_problems(plan: dict[str, Any]) -> list[str]:
    """What in the plan is reachable from the internet. In this order:
    1. For each resource of a type in PUBLIC_SETTINGS whose setting is true: "<address> has a public address
       (<setting> is true)."
    2. For each resource of a type in PUBLIC_TYPES: "<address> is a way in from the internet; the service has
       none."
    3. For each aws_s3_bucket_public_access_block without all of BLOCK_SETTINGS true: "<address> leaves <the
       settings not true, joined by ", "> off, so the bucket can be made public."
    4. For each aws_s3_bucket_policy that does not deny every request but those through the firm's VPC endpoint
       (denies_all_but_endpoint, for the policy's `bucket`): "<address> does not limit the bucket to the firm's VPC
       endpoint."
    5. For each aws_s3_bucket that no aws_s3_bucket_policy in the plan names (by its `bucket`): "<address> has no
       bucket policy; limit it to the firm's VPC endpoint."
    """
    problems = []
    for address, type_, after in in_plan(plan, *PUBLIC_SETTINGS):
        if after.get(PUBLIC_SETTINGS[type_]):
            problems.append(f"{address} has a public address ({PUBLIC_SETTINGS[type_]} is true).")
    for address, _, _ in in_plan(plan, *PUBLIC_TYPES):
        problems.append(f"{address} is a way in from the internet; the service has none.")
    for address, _, after in in_plan(plan, "aws_s3_bucket_public_access_block"):
        off = [name for name in BLOCK_SETTINGS if after.get(name) is not True]
        if off:
            problems.append(f"{address} leaves {', '.join(off)} off, so the bucket can be made public.")
    policies = in_plan(plan, "aws_s3_bucket_policy")
    for address, _, after in policies:
        if not denies_all_but_endpoint(str(after.get("policy") or "{}"), str(after.get("bucket"))):
            problems.append(f"{address} does not limit the bucket to the firm's VPC endpoint.")
    named = {after.get("bucket") for _, _, after in policies}
    for address, _, after in in_plan(plan, "aws_s3_bucket"):
        if after.get("bucket") not in named:
            problems.append(f"{address} has no bucket policy; limit it to the firm's VPC endpoint.")
    return problems


def demo() -> None:
    """The pilot's network, then the firm's."""
    for name in ("plan-pilot.json", "plan.json"):
        print(f"{name}:")
        plan = load(name)
        for line in ingress_problems(plan) + exposure_problems(plan) or ["Private: nothing reachable but the way in."]:
            print(" ", line)


if __name__ == "__main__":
    demo()
