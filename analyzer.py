import json
import os
import re
import sys

folder = sys.argv[1] if len(sys.argv) > 1 else "outputs"
cfg = open(os.path.join(folder, "show_running-config.txt")).read()
findings = []


def add(rule, sev, cat, where, issue):
    findings.append({"rule": rule, "severity": sev, "category": cat,
                     "where": where, "issue": issue})


def has(pattern):
    return re.search(pattern, cfg, re.M) is not None


# ---- global rules ----
GLOBAL_RULES = [
    # id,    sev,      category,      issue,                                    kind,          regex
    ("G-001", "MEDIUM", "security",     "SSH version 2 not enforced",
     "must_have",   r"^ip ssh version 2"),
    ("G-002", "HIGH",  "security",     "No enable secret configured",
        "must_have",   r"^enable secret"),
    ("G-003", "LOW",   "security",     "Password encryption service disabled",
        "must_have",   r"^service password-encryption"),
    ("G-004", "LOW",   "hygiene",      "No NTP server configured",
        "must_have",   r"^ntp server"),
    ("G-005", "LOW",   "hygiene",      "No remote logging host",
        "must_have",   r"^logging host"),
    ("G-006", "HIGH",  "security",     "Default SNMP community string in use",
        "must_not_have", r"^snmp-server community (public|private)\b"),
    ("G-007", "MEDIUM", "security",     "HTTP server enabled (use HTTPS only)",
        "must_not_have", r"^ip http server"),
    # new rules: just add lines
    ("G-008", "MEDIUM", "security",     "AAA not enabled",
        "must_have",   r"^aaa new-model"),
    ("G-009", "LOW",   "security",     "No login banner",
        "must_have",   r"^banner (login|motd)"),
    ("G-010", "MEDIUM", "security",     "Source routing not disabled",
        "must_have",   r"^no ip source-route"),
    ("G-011", "LOW",   "hygiene",      "Log timestamps not configured",
        "must_have",   r"^service timestamps log"),
    ("G-012", "MEDIUM", "performance",  "Rapid-PVST not enabled",
        "must_have",   r"^spanning-tree mode rapid-pvst"),
    ("G-013", "HIGH",  "security",     "Local user with non-secret password",
        "must_not_have", r"^username \S+ .*\bpassword\b"),
    ("G-014", "HIGH",  "security",     "SNMP write community configured",
        "must_not_have", r"^snmp-server community \S+ (RW|rw)"),
]

for rid, sev, cat, issue, kind, rx in GLOBAL_RULES:
    found = has(rx)
    if (kind == "must_have" and not found) or (kind == "must_not_have" and found):
        add(rid, sev, cat, "global", issue)
# ---- split config into blocks (interfaces and lines) ----
blocks, cur = [], None
for ln in cfg.splitlines():
    if ln.startswith(("interface ", "line ")):
        cur = {"head": ln.strip(), "body": []}
        blocks.append(cur)
    elif cur is not None and ln.startswith(" "):
        cur["body"].append(ln.strip())
    else:
        cur = None

# ---- VTY rule ----
for b in blocks:
    if b["head"].startswith("line vty"):
        if re.search(r"transport input .*(telnet|all)", " ".join(b["body"])):
            add("V-001", "HIGH", "security",
                b["head"], "Telnet allowed on VTY lines")

# ---- interface rules ----
PHYS = re.compile(
    r"^(Gigabit|TenGigabit|FastEthernet|TwentyFive|FortyGigabit|HundredGig|Ethernet)")
phys = [b for b in blocks
        if b["head"].startswith("interface ") and PHYS.match(b["head"].split()[1])]
iface_findings = 0

for b in phys:
    name, body = b["head"].split()[1], b["body"]
    before = len(findings)
    shut = "shutdown" in body
    routed = "no switchport" in body
    if not shut and not any(l.startswith("description ") for l in body):
        add("I-001", "LOW", "documentation", name,
            "Active port has no description")
    if not shut and not routed:
        if "switchport mode trunk" in body:
            if not any(l.startswith("switchport trunk allowed vlan") for l in body):
                add("I-003", "MEDIUM", "performance",
                    name, "Trunk allows all VLANs")
        elif "switchport mode access" in body:
            vlan = [l for l in body if l.startswith("switchport access vlan")]
            if not vlan or vlan[0].split()[-1] == "1":
                add("I-005", "LOW", "hygiene", name,
                    "Access port on default VLAN 1")
            if "spanning-tree portfast" not in body:
                add("I-004", "LOW", "performance", name,
                    "Access port without PortFast")
        else:
            add("I-006", "LOW", "security", name,
                "Port mode not set explicitly (DTP default)")
    iface_findings += len(findings) - before

host = re.search(r"^hostname (\S+)", cfg, re.M)
clutter = round(iface_findings / max(len(phys), 1), 2)
result = {"device": host.group(1) if host else "unknown",
          "interfaces_checked": len(phys), "total_findings": len(findings),
          "clutter_score": clutter, "findings": findings}
json.dump(result, open(os.path.join(folder, "findings.json"), "w"), indent=2)

order = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
for f in sorted(findings, key=lambda x: order[x["severity"]]):
    print(f"[{f['severity']:6}] {f['rule']}  {f['where']}: {f['issue']}")
print(f"\nDevice: {result['device']} | Interfaces: {len(phys)} | "
      f"Findings: {len(findings)} | Clutter score: {clutter}")
