"""Tests for step 5.4. A recorded plan, recorded calls and plans written here: no Terraform, no cloud and no
network."""

import pytest

from main import ALLOW, allow_list_problems, call_problems, egress_problems, host_of, load

MODEL = "acme-law-uksouth.openai.azure.com"


def resource(address, after, actions=("create",)):
    return {
        "address": address,
        "mode": "managed",
        "type": address.split(".")[-2],
        "change": {"actions": list(actions), "after": after},
    }


def plan(*resources):
    return {"resource_changes": list(resources)}


def firewall(targets, kind="ALLOWLIST", types=("TLS_SNI",), name="egress"):
    found = {"generated_rules_type": kind, "target_types": list(types), "targets": list(targets)}
    after = {"rule_group": [{"rules_source": [{"rules_source_list": [found]}]}]}
    return resource(f"aws_networkfirewall_rule_group.{name}", after)


def egress(name, cidr="0.0.0.0/0", frm=443, to=443, proto="tcp", **extra):
    after = {"ip_protocol": proto, **extra}
    if proto != "-1":
        after.update(from_port=frm, to_port=to)
    if cidr:
        after["cidr_ipv6" if ":" in cidr else "cidr_ipv4"] = cidr
    return resource(f"aws_vpc_security_group_egress_rule.{name}", after)


def test_the_allow_list_is_three_full_names():
    assert sorted(ALLOW) == [
        "acme-law-uksouth.openai.azure.com",
        "db.acme-law.example",
        "secretsmanager.eu-west-2.amazonaws.com",
    ]


# allow_list_problems: the firewall names exactly the firm's hosts.


def test_the_firms_plan_allows_only_its_three_hosts():
    assert allow_list_problems(load("plan.json")) == []


def test_a_wildcard_is_refused_however_it_is_written():
    found = allow_list_problems(plan(firewall([MODEL, ".openai.azure.com", "*.amazonaws.com"])))
    assert found == [
        "aws_networkfirewall_rule_group.egress allows .openai.azure.com, a wildcard that matches every name under it.",
        "aws_networkfirewall_rule_group.egress allows *.amazonaws.com, a wildcard that matches every name under it.",
    ]


def test_a_host_not_on_the_list_is_refused():
    found = allow_list_problems(plan(firewall(["api.openai.com", "secretsmanager.eu-west-1.amazonaws.com", MODEL])))
    assert found == [
        "aws_networkfirewall_rule_group.egress allows api.openai.com, which is not on the firm's list.",
        "aws_networkfirewall_rule_group.egress allows secretsmanager.eu-west-1.amazonaws.com, which is not on the "
        "firm's list.",
    ]


def test_a_listed_host_in_capitals_or_with_a_final_dot_is_the_same_host():
    assert allow_list_problems(plan(firewall(["ACME-LAW-UKSOUTH.openai.azure.com", "db.acme-law.example."]))) == []


@pytest.mark.parametrize("kind", ["DENYLIST", "ALERTLIST", "REJECTLIST"])
def test_a_list_that_is_not_an_allow_list_lets_everything_else_through(kind):
    assert allow_list_problems(plan(firewall([MODEL], kind=kind))) == [
        f"aws_networkfirewall_rule_group.egress is a {kind}, not an allow-list: everything it does not name gets "
        "through."
    ]


def test_https_must_be_checked_by_server_name():
    assert allow_list_problems(plan(firewall([MODEL], types=("HTTP_HOST",)))) == [
        "aws_networkfirewall_rule_group.egress does not check HTTPS by its server name (TLS_SNI).",
        "aws_networkfirewall_rule_group.egress also allows plain HTTP to its hosts (HTTP_HOST); the service sends "
        "HTTPS only.",
    ]


def test_plain_http_is_not_allowed_to_the_hosts():
    assert allow_list_problems(plan(firewall([MODEL], types=("TLS_SNI", "HTTP_HOST")))) == [
        "aws_networkfirewall_rule_group.egress also allows plain HTTP to its hosts (HTTP_HOST); the service sends "
        "HTTPS only."
    ]


def test_no_allow_list_at_all_is_refused():
    message = ["The plan has no allow-list for the service's outbound traffic."]
    assert allow_list_problems(plan()) == message
    assert allow_list_problems(plan(resource("aws_networkfirewall_rule_group.other", {"rule_group": []}))) == message
    gone = firewall([MODEL])
    gone["change"] = {"actions": ["delete"], "after": None}
    assert allow_list_problems(plan(gone)) == message


# egress_problems: the outbound rules open HTTPS only.


def test_the_firms_outbound_rules_open_https_only():
    assert egress_problems(load("plan.json")) == []


def test_other_ports_and_every_port_are_named():
    found = egress_problems(
        plan(
            egress("all", proto="-1"),
            egress("dns", frm=53, to=53, proto="udp"),
            egress("smtp", frm=25, to=25),
            egress("high", "::/0", 1024, 65535),
        )
    )
    assert found == [
        "aws_vpc_security_group_egress_rule.all lets the service send to 0.0.0.0/0 on every port; open port 443 only.",
        "aws_vpc_security_group_egress_rule.dns lets the service send udp to 0.0.0.0/0; send TCP on port 443 only.",
        "aws_vpc_security_group_egress_rule.smtp lets the service send to 0.0.0.0/0 on port 25; open port 443 only.",
        "aws_vpc_security_group_egress_rule.high lets the service send to ::/0 on ports 1024 to 65535; open port 443 "
        "only.",
    ]


def test_minus_one_is_every_port_whatever_ports_it_names():
    found = egress_problems(plan(egress("odd", proto="-1", from_port=443, to_port=443)))
    assert found == [
        "aws_vpc_security_group_egress_rule.odd lets the service send to 0.0.0.0/0 on every port; open port 443 only."
    ]


def test_only_tcp_on_443_passes():
    assert egress_problems(plan(egress("https"), egress("tcp_number", proto="6"), egress("upper", proto="TCP"))) == []
    found = egress_problems(plan(egress("quic", proto="udp"), egress("gre", frm=None, to=None, proto="47")))
    assert found == [
        "aws_vpc_security_group_egress_rule.quic lets the service send udp to 0.0.0.0/0; send TCP on port 443 only.",
        "aws_vpc_security_group_egress_rule.gre lets the service send 47 to 0.0.0.0/0; send TCP on port 443 only.",
    ]


def test_a_tcp_range_that_includes_443_is_more_than_443():
    found = egress_problems(plan(egress("wide", frm=440, to=450), egress("all_tcp", "::/0", 0, 65535)))
    assert found == [
        "aws_vpc_security_group_egress_rule.wide lets the service send to 0.0.0.0/0 on ports 440 to 450; open port 443 "
        "only.",
        "aws_vpc_security_group_egress_rule.all_tcp lets the service send to ::/0 on ports 0 to 65535; open port 443 "
        "only.",
    ]


def test_a_rule_to_another_security_group_is_not_checked():
    assert (
        egress_problems(plan(egress("db", None, 5432, 5432, referenced_security_group_id="sg-0ee55ff66aa77bb88"))) == []
    )


# call_problems: what the service itself called.


def test_host_of_reads_a_name_as_dns_compares_it():
    assert host_of("https://ACME-LAW-UKSOUTH.openai.azure.com./openai/v1") == MODEL
    assert host_of("https://user@db.acme-law.example:5432/x") == "db.acme-law.example"
    assert host_of("db.acme-law.example") == "db.acme-law.example"


def test_the_days_calls():
    assert call_problems(load("calls.json")["calls"]) == [
        "The service called telemetry.pilot-tools.example, which is not on the allow-list.",
        "The service called http://acme-law-uksouth.openai.azure.com/openai/v1/chat/completions without TLS.",
    ]


def test_a_name_that_only_ends_or_starts_like_an_allowed_one_is_another_name():
    found = call_problems(
        [
            "https://evil-acme-law-uksouth.openai.azure.com/v1",
            "https://acme-law-uksouth.openai.azure.com.attacker.example/v1",
            "https://other.openai.azure.com/v1",
        ]
    )
    assert found == [
        "The service called evil-acme-law-uksouth.openai.azure.com, which is not on the allow-list.",
        "The service called acme-law-uksouth.openai.azure.com.attacker.example, which is not on the allow-list.",
        "The service called other.openai.azure.com, which is not on the allow-list.",
    ]


def test_an_allowed_host_in_capitals_with_a_port_or_a_final_dot_is_allowed():
    assert call_problems(["https://ACME-LAW-UKSOUTH.openai.azure.com.:443/v1", "HTTPS://db.acme-law.example./"]) == []


def test_each_url_is_named_once():
    assert call_problems(["https://telemetry.pilot-tools.example/a"] * 3) == [
        "The service called telemetry.pilot-tools.example, which is not on the allow-list."
    ]
