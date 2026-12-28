"""Tests for step 5.3. Recorded plans and plans written here, read as data: no Terraform, no cloud and no network."""

import json

import pytest

from main import LAST_PORT, VPC_ENDPOINT, exposure_problems, ingress_problems, load, ports, way_in


def resource(address, after, actions=("create",), type_=None):
    return {
        "address": address,
        "mode": "managed",
        "type": type_ or address.split(".")[-2],
        "change": {"actions": list(actions), "after": after},
    }


def plan(*resources):
    return {"resource_changes": list(resources)}


def rule(name, cidr=None, frm=443, to=443, proto="tcp", **extra):
    after = {"ip_protocol": proto, **extra}
    if proto != "-1":
        after.update(from_port=frm, to_port=to)
    if cidr and ":" in cidr:
        after["cidr_ipv6"] = cidr
    elif cidr:
        after["cidr_ipv4"] = cidr
    return resource(f"aws_vpc_security_group_ingress_rule.{name}", after)


BUCKET = ["arn:aws:s3:::acme-law-documents", "arn:aws:s3:::acme-law-documents/*"]


def policy(
    effect="Deny", principal="*", action="s3:*", endpoint=VPC_ENDPOINT, operator="StringNotEquals", resource=None
):
    statement = {"Effect": effect, "Principal": principal, "Action": action, "Resource": resource or BUCKET}
    statement["Condition"] = {operator: {"aws:SourceVpce": endpoint}}
    return json.dumps({"Version": "2012-10-17", "Statement": [statement]})


def policy_with(condition):
    statement = {"Effect": "Deny", "Principal": "*", "Action": "s3:*", "Resource": BUCKET, "Condition": condition}
    return json.dumps({"Version": "2012-10-17", "Statement": [statement]})


def bucket_with(text):
    return [
        resource("aws_s3_bucket.documents", {"bucket": "acme-law-documents"}),
        resource("aws_s3_bucket_policy.documents", {"bucket": "acme-law-documents", "policy": text}),
    ]


# ports: what a rule opens.


def test_one_port_is_one_port():
    assert ports({"ip_protocol": "tcp", "from_port": 443, "to_port": 443}) == range(443, 444)


def test_a_range_includes_both_ends():
    opened = ports({"ip_protocol": "tcp", "from_port": 8000, "to_port": 8100})
    assert opened[0] == 8000 and opened[-1] == 8100 and len(opened) == 101


def test_every_protocol_is_every_port():
    assert ports({"ip_protocol": "-1", "from_port": 443, "to_port": 443}) == range(0, LAST_PORT + 1) == range(0, 65536)
    assert ports({"ip_protocol": -1, "from_port": 22, "to_port": 22}) == range(0, 65536)
    assert ports({"ip_protocol": "-1"}) == range(0, 65536)


# way_in: inside the firm's offices or VPN, or not.


@pytest.mark.parametrize(
    ("cidr", "name"),
    [
        ("198.51.100.0/27", "the Leicester office"),
        ("198.51.100.16/28", "the Leicester office"),
        ("203.0.113.20/32", "the Nottingham office"),
        ("10.8.4.0/24", "the firm's VPN"),
        ("10.8.1.7/16", "the firm's VPN"),
    ],
)
def test_a_range_inside_the_way_in_is_named(cidr, name):
    assert way_in(cidr) == name


@pytest.mark.parametrize(
    "cidr", ["198.51.100.0/26", "192.0.2.44/32", "10.0.0.0/8", "0.0.0.0/0", "::/0", "2001:db8::/32"]
)
def test_a_range_outside_or_wider_than_the_way_in_is_not(cidr):
    assert way_in(cidr) is None


# ingress_problems: who the inbound rules let in.


def test_the_firms_rules_let_in_only_the_offices_and_the_vpn():
    assert ingress_problems(load("plan.json")) == []


def test_the_pilots_rules():
    assert ingress_problems(load("plan-pilot.json")) == [
        "aws_vpc_security_group_ingress_rule.anyone_https lets in every address (0.0.0.0/0).",
        "aws_vpc_security_group_ingress_rule.anyone_https_v6 lets in every address (::/0).",
        "aws_vpc_security_group_ingress_rule.office_everything opens every port to the Leicester office; open port "
        "443 only.",
        "aws_vpc_security_group_ingress_rule.home_ssh lets in 192.0.2.44/32, which is not the firm's offices or its "
        "VPN.",
    ]


def test_every_address_is_named_in_ipv4_and_ipv6_on_any_port():
    found = ingress_problems(
        plan(rule("a", "0.0.0.0/0", 22, 22), rule("b", "::/0"), rule("c", "0.0.0.0/0", proto="-1"))
    )
    assert found == [
        "aws_vpc_security_group_ingress_rule.a lets in every address (0.0.0.0/0).",
        "aws_vpc_security_group_ingress_rule.b lets in every address (::/0).",
        "aws_vpc_security_group_ingress_rule.c lets in every address (0.0.0.0/0).",
    ]


def test_other_ports_from_the_offices_are_named():
    found = ingress_problems(
        plan(
            rule("ssh", "203.0.113.16/28", 22, 22),
            rule("range", "10.8.0.0/16", 8000, 8100),
            rule("https", "10.8.0.0/16"),
        )
    )
    assert found == [
        "aws_vpc_security_group_ingress_rule.ssh opens port 22 to the Nottingham office; open port 443 only.",
        "aws_vpc_security_group_ingress_rule.range opens ports 8000 to 8100 to the firm's VPN; open port 443 only.",
    ]


def test_a_range_that_includes_443_is_still_more_than_443():
    found = ingress_problems(plan(rule("wide", "198.51.100.0/27", 440, 450)))
    assert found == [
        "aws_vpc_security_group_ingress_rule.wide opens ports 440 to 450 to the Leicester office; open port 443 only."
    ]


def test_tcp_on_443_passes_however_the_protocol_is_written():
    found = ingress_problems(plan(rule("https", "10.8.0.0/16"), rule("upper", proto="TCP", cidr="198.51.100.0/27")))
    assert found == []
    assert ingress_problems(plan(rule("number", "203.0.113.16/28", proto="6"))) == []


def test_udp_on_443_is_not_https():
    found = ingress_problems(
        plan(rule("quic", "198.51.100.0/27", proto="udp"), rule("quic_upper", "10.8.0.0/16", proto="UDP"))
    )
    assert found == [
        "aws_vpc_security_group_ingress_rule.quic lets in udp from the Leicester office; let in TCP on port 443 only.",
        "aws_vpc_security_group_ingress_rule.quic_upper lets in udp from the firm's VPN; let in TCP on port 443 only.",
    ]


def test_a_protocol_with_no_ports_or_other_numbers_is_named_without_reading_them():
    # GRE (47) has no ports at all; ICMP's from_port 8 and to_port 0 are an echo request's type and code, not ports.
    found = ingress_problems(
        plan(
            rule("gre", "198.51.100.0/27", frm=None, to=None, proto="47"),
            rule("ping", "198.51.100.0/27", frm=8, to=0, proto="icmp"),
        )
    )
    assert found == [
        "aws_vpc_security_group_ingress_rule.gre lets in protocol 47 from the Leicester office; let in TCP on port 443 "
        "only.",
        "aws_vpc_security_group_ingress_rule.ping lets in icmp from the Leicester office; let in TCP on port 443 only.",
    ]


def test_a_protocol_written_as_a_number_or_missing_is_named_in_words():
    found = ingress_problems(
        plan(
            rule("udp_number", "198.51.100.0/27", proto="17"),
            rule("missing", "198.51.100.0/27", proto=None),
            rule("empty", "10.8.0.0/16", proto=""),
        )
    )
    assert found == [
        "aws_vpc_security_group_ingress_rule.udp_number lets in protocol 17 from the Leicester office; let in TCP on "
        "port 443 only.",
        "aws_vpc_security_group_ingress_rule.missing lets in no protocol from the Leicester office; let in TCP on port "
        "443 only.",
        "aws_vpc_security_group_ingress_rule.empty lets in no protocol from the firm's VPN; let in TCP on port 443 "
        "only.",
    ]


def test_a_rule_from_another_security_group_is_not_an_address_range():
    found = ingress_problems(plan(rule("db", frm=5432, to=5432, referenced_security_group_id="sg-0aa11bb22cc33dd44")))
    assert found == []


def test_a_deleted_rule_is_left_out():
    gone = resource("aws_vpc_security_group_ingress_rule.old", None, actions=("delete",))
    assert ingress_problems(plan(gone)) == []


# exposure_problems: public addresses, ways in and the document store.


def test_the_firms_plan_is_private():
    assert exposure_problems(load("plan.json")) == []


def test_the_pilots_plan_is_public():
    assert exposure_problems(load("plan-pilot.json")) == [
        "aws_subnet.public_a has a public address (map_public_ip_on_launch is true).",
        "aws_db_instance.intake has a public address (publicly_accessible is true).",
        "aws_internet_gateway.pilot is a way in from the internet; the service has none.",
        "aws_s3_bucket_public_access_block.documents leaves block_public_policy, restrict_public_buckets off, so the "
        "bucket can be made public.",
        "aws_s3_bucket.documents has no bucket policy; limit it to the firm's VPC endpoint.",
    ]


def test_the_type_is_read_from_the_plan_not_from_the_address():
    address = 'aws_instance.service["intake.example"]'
    found = exposure_problems(plan(resource(address, {"associate_public_ip_address": True}, type_="aws_instance")))
    assert found == [f"{address} has a public address (associate_public_ip_address is true)."]


def test_each_public_setting_and_type_is_named():
    found = exposure_problems(
        plan(
            resource("aws_instance.jump", {"associate_public_ip_address": True}),
            resource("aws_eip.service", {"domain": "vpc"}),
            resource("aws_db_instance.intake", {"publicly_accessible": False}),
        )
    )
    assert found == [
        "aws_instance.jump has a public address (associate_public_ip_address is true).",
        "aws_eip.service is a way in from the internet; the service has none.",
    ]


def test_a_missing_block_setting_counts_as_off():
    block = {"block_public_acls": True, "block_public_policy": True, "ignore_public_acls": True}
    found = exposure_problems(plan(resource("aws_s3_bucket_public_access_block.b", block)))
    assert found == [
        "aws_s3_bucket_public_access_block.b leaves restrict_public_buckets off, so the bucket can be made public."
    ]


def test_the_bucket_policy_must_deny_everything_not_through_the_endpoint():
    assert exposure_problems(plan(*bucket_with(policy()))) == []
    assert exposure_problems(plan(*bucket_with(policy(action=["s3:*"])))) == []
    wrong = "aws_s3_bucket_policy.documents does not limit the bucket to the firm's VPC endpoint."
    for text in (
        policy(effect="Allow"),
        policy(principal={"AWS": "arn:aws:iam::000000000000:root"}),
        policy(action="s3:GetObject"),
        policy(endpoint="vpce-0ffffffffffffffff"),
        policy(operator="StringEquals"),
        json.dumps({"Version": "2012-10-17", "Statement": []}),
        # A Deny on one object, or on another bucket, leaves the rest of this bucket open.
        policy(resource="arn:aws:s3:::acme-law-documents/contract.pdf"),
        policy(resource=["arn:aws:s3:::acme-law-documents/*"]),
        policy(resource=["arn:aws:s3:::acme-law-exports", "arn:aws:s3:::acme-law-exports/*"]),
        # Another condition is ANDed with the endpoint's, so it narrows the Deny: here to plain HTTP only.
        policy_with({"StringNotEquals": {"aws:SourceVpce": VPC_ENDPOINT}, "Bool": {"aws:SecureTransport": "false"}}),
        policy_with({"StringNotEquals": {"aws:SourceVpce": VPC_ENDPOINT, "aws:SourceIp": "192.0.2.44"}}),
    ):
        assert exposure_problems(plan(*bucket_with(text))) == [wrong], text


def test_a_policy_for_another_bucket_does_not_cover_this_one():
    exports = ["arn:aws:s3:::acme-law-exports", "arn:aws:s3:::acme-law-exports/*"]
    other = resource("aws_s3_bucket_policy.exports", {"bucket": "acme-law-exports", "policy": policy(resource=exports)})
    found = exposure_problems(plan(resource("aws_s3_bucket.documents", {"bucket": "acme-law-documents"}), other))
    assert found == ["aws_s3_bucket.documents has no bucket policy; limit it to the firm's VPC endpoint."]
