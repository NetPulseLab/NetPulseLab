import os
import json
from netmiko import ConnectHandler

device = {
    "device_type": "cisco_xe",
    "host": os.environ["SBX_HOST"],
    "port": int(os.environ.get("SBX_PORT", 22)),
    "username": os.environ["SBX_USER"],
    "password": os.environ["SBX_PASS"],
}

commands = [
    "show running-config",
    "show version",
    "show ip interface brief",
    "show interfaces description",
    "show interfaces status",
    "show vlan brief",
    "show cdp neighbors detail",
    "show mac address-table",
]

os.makedirs("outputs", exist_ok=True)
with ConnectHandler(**device) as conn:
    print("Connected to", conn.find_prompt())
    for cmd in commands:
        name = cmd.replace(" ", "_")
        raw = conn.send_command(cmd)
        open(f"outputs/{name}.txt", "w").write(raw)
        try:
            parsed = conn.send_command(cmd, use_textfsm=True)
            if isinstance(parsed, list):
                json.dump(parsed, open(f"outputs/{name}.json", "w"), indent=2)
        except Exception as e:
            print("No parse for", cmd, e)
        print("Saved", cmd)
