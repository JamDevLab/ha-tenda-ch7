"""Print ONVIF events of a Tenda CH7 for a given time (read-only).

Usage: python3 -m pytenda.listen_events <host> [seconds]
Credentials come from TENDA_USER and TENDA_PASS (or TENDA_PASS_<last octet>).
"""

from __future__ import annotations

import os
import re
import sys
import time

from .onvif import OnvifClient, find_all

WSA_NS = 'xmlns:wsa="http://www.w3.org/2005/08/addressing"'
EV_NS = "http://www.onvif.org/ver10/events/wsdl"


def wsa_header(action: str, to: str) -> str:
    return f"<wsa:Action>{action}</wsa:Action><wsa:To>{to}</wsa:To>"


def parse_notifications(xml: str) -> list[dict]:
    events = []
    for msg in find_all("NotificationMessage", xml):
        topic = (find_all("Topic", msg) or ["?"])[0].strip()
        utc = re.findall(r'UtcTime="([^"]+)"', msg)
        op = re.findall(r'PropertyOperation="(\w+)"', msg)
        items = dict(re.findall(r'<(?:\w+:)?SimpleItem Name="([^"]+)" Value="([^"]*)"', msg))
        events.append({"topic": topic, "utc": utc[0] if utc else None,
                       "op": op[0] if op else None, "items": items})
    return events


def listen(host: str, seconds: int) -> None:
    octet = host.rsplit(".", 1)[-1]
    password = os.environ.get(f"TENDA_PASS_{octet}") or os.environ["TENDA_PASS"]
    client = OnvifClient(host, os.environ["TENDA_USER"], password, timeout=20)
    event_url = f"http://{host}:80/onvif/event_service"
    answer = client.post(event_url, f'<CreatePullPointSubscription xmlns="{EV_NS}">'
                         f"<InitialTerminationTime>PT{seconds + 60}S</InitialTerminationTime>"
                         "</CreatePullPointSubscription>")
    address = (find_all("Address", answer) or [event_url])[0]
    pull_hdr = wsa_header(f"{EV_NS}/PullPointSubscription/PullMessagesRequest", address)
    print(f"{time.strftime('%H:%M:%S')} listening {seconds}s on {host}", flush=True)
    end = time.time() + seconds
    try:
        while time.time() < end:
            xml = client.post(address, f'<PullMessages xmlns="{EV_NS}"><Timeout>PT10S</Timeout>'
                              "<MessageLimit>20</MessageLimit></PullMessages>", pull_hdr, WSA_NS)
            for ev in parse_notifications(xml):
                print(f"{time.strftime('%H:%M:%S')} {ev['topic']} {ev['op']} {ev['items']}",
                      flush=True)
    finally:
        client.post(address, '<Unsubscribe xmlns="http://docs.oasis-open.org/wsn/b-2"/>',
                    wsa_header("http://docs.oasis-open.org/wsn/bw-2/SubscriptionManager/"
                               "UnsubscribeRequest", address), WSA_NS)
        print(f"{time.strftime('%H:%M:%S')} done", flush=True)


if __name__ == "__main__":
    listen(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 60)
