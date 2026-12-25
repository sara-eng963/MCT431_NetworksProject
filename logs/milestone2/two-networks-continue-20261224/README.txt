B on a different network from the laptop, 24 December 2026, 09:54. Custom protocol through the internet link (relay).
Laptop: 172.20.10.3 on "Kaboo". A on COM3. B on another network, not on this laptop's USB. Times are in
../batch-continue-20261224/gateway/events.jsonl and the two relay-*.jsonl files from 09:54.

Different networks: while B was inspecting parts, TCP to its old address 172.20.10.4 timed out and its MAC was not
in the laptop's ARP table.

Batch 3028459807 (50 parts, 500 ms, inspection 300 ms, room 10): B restarted after part 8 (its boot id changed; the
cause is not known). The batch waited, B was back 13.6 s after the fault, and the batch continued by itself.
50 of 50, 40 accepted and 10 rejected, all verdicts correct. user-batch.pcapng holds the second part of this batch only.

Batch 3340549925 (inspection 800 ms): Fault after 20 parts, queue full. This is the documented policy: B needed
about 1.04 s for each part and A made one every 0.5 s. user-batch-2.pcapng starts after this fault.

Time per part through the internet: 534 ms (median) with 300 ms inspection, 1040 ms with 800 ms inspection.
That is about 0.24 s more than the inspection time.

Not done here: a sensor failure while B is on the other network.
