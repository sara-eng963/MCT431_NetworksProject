MCT431 | ESP32 B and the laptop on two separate networks

24 December 2026. ESP32 A (68:09:47:4c:5a:b4, COM9) on the laptop's USB. ESP32 B (3c:8a:1f:af:c2:18).
The laptop and B were on two different routers. Both routers use the 192.168.1.x range, but they are
separate: router MACs 10:24:07:75:85:9f (laptop) and 10:24:07:73:ab:35 (B).

BEST EVIDENCE: phone-hotspot/ (02:42 to 02:53)
  The laptop was on the house Wi-Fi (192.168.1.47) and B on an iPhone hotspot (172.20.10.2).
  relay-annotated.pcapng     the direct attempt that gets no answer (3, 4) and the encrypted link
  results.json               10 of 11 as first scored. "Every job was answered" was a counting mistake:
                             one job was sent twice and counted twice. recount.json has the corrected
                             count from the same log: 20 of 20 jobs answered.
  off-and-on/outage.json     hotspot turned off during a batch, then on. The gateway went to Fault, made no
                             more parts, and recovered with Stop once B had rejoined. B lost and rejoined
                             its own network and the laptop stayed on its own.
  off-and-on/outage-annotated.pcapng     the same, 4 labelled packets

The runs below came first, with B on a second router.

PASSED: batch across the two networks (02:28, scripts/validate_relay.py, 11 of 11)
  results.json               each check. The laptop could not ping B or connect to it directly.
  relay-batch.png            the operator page after the 20-part batch
  relay-annotated.pcapng     5 labelled packets (relay.pcapng has no comments), laptop side only.
                             The failed direct attempt is not in it: with no reply to ARP, the laptop
                             had nowhere to send the packet.
  gateway/                   events, batches and every decrypted inspection message

PASSED, BUT A DIFFERENT TEST THAN PLANNED: laptop-network-loss/ (02:29 to 02:35)
  The plan was to turn B's network off. The laptop's network went off instead, and Windows then moved
  the laptop to B's network. The system went to Fault, made no more parts, and recovered with Stop.
  After the move both were on one network, so the recovery does not count as cross-network evidence.
  outage.json                the times of each step

FAILED: first-hotspot/ (B on a phone hotspot, 172.20.10.2)
  The direct connection failed as expected, but B did not answer through the internet, so no batch ran.
  B answered in 0.6 s after a restart. A weak signal is suspected, not proven.
