Dashboard with both real boards, 24 December 2026. A on COM3, B at 172.20.10.4 (firmware 1.3.3, encrypted).
Times are the gateway's local time; gateway/events.jsonl has every event.

08:37:55  Batch of 20, one part per 1.0 s, inspection 0.6 s: complete, 16 accepted, 4 rejected.
08:38:27  Batch of 20, one part per 0.4 s, inspection 0.9 s: pause, resume, then a simulated sensor failure.
          B slept, the page showed the fault, and Stop cleared it after the repair.
08:39:43  B slept after 30 s without work.
08:40:16  Starting a batch woke B (running 18.9 s after the click): complete, 16 accepted, 4 rejected.
08:41:38  Batch of 50, one part per 0.5 s, inspection 1.0 s, room for 10, set by the operator:
          the queue filled and the line stopped with a fault, as documented.

dashboard-real-batch.pcapng holds B's traffic from 08:37:44 to 08:41:32. It does not contain the
last batch. Connection attempts without an answer in it are from the times B was asleep.
