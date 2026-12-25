"""The text of the report. F, T and S add numbered figures, tables and sections; {key} refers to one of them."""
import diagrams as d
from data import *

def write(S, F, T, P, H):
    svg = lambda n: f'<img src="img/{n}.svg">'
    ws = lambda n: f'<img class="ws" src="img/ws-{n}.png">'
    ui = lambda n, r='1192/790': f'<img class="ui" src="img/ui-{n}.png" style="aspect-ratio:{r}">'

    S('summary', 'Summary')
    P('''We built a small production line out of two ESP32 boards, a gateway PC and an operator page. ESP32 A makes virtual parts. The gateway
    puts them in a queue. ESP32 B inspects each part and decides if it passes or fails. The operator starts, pauses and stops the line from a
    web page or over MQTT.''')
    P('''The parts are virtual, but the communication is real. Every part crosses a USB cable and a Wi-Fi network, and each inspection has a job
    number that can be found again in the Wireshark captures.''')
    P('''In Milestone 2 we measured six ways of carrying the same message, chose one for the inspection station with our own data, added
    commands with a login over MQTT, and built all five bonus features.''')
    T('keynumbers', ['What we checked', 'Result'], [
        ['Benchmark runs', '216 runs of 500 messages: 180 over Wi-Fi in one session, 36 over USB'],
        ['Typical reply time', 'UDP 6.8 ms, TCP 7.4 ms, Modbus TCP 10.8 ms, MQTT QoS 0 13.2 ms, MQTT QoS 1 16.3 ms, USB serial 16.0 ms'],
        ['Protocol for the inspection station', 'Our own messages over TCP, encrypted with AES-256-GCM'],
        ['MQTT commands', '17 of 17 live checks passed, including refused logins and malformed commands'],
        ['Sleep and recovery', 'After a sensor failure or a restart of B, the same batch continues with the same part'],
        ['Two isolated networks', 'A batch ran with the gateway on house Wi-Fi and B on a phone hotspot'],
        ['Wireless update', 'New firmware in 39.5 s, and B returns to the old version by itself if the new one fails'],
        ['Automated tests', '143 of 143 passed'],
    ], 'The main results', w=[32, 68])

    S('checklist', 'Where each requirement is covered')
    P('This list follows the project description and the bonus sheet item by item.')
    c = lambda k: '{sec:' + k + '}'
    T('req', ['Item', 'Requirement', 'How it is met', 'Section'], [
        ['I', 'Both modes, selectable from the operator PC', 'A switch at the top of the page', c('modes')],
        ['II', 'Batch with a target, unique part numbers, recorded result', 'Each part has a 64-bit number and one row in the batch file', c('production')],
        ['III', 'Configurable rule (N, K), decided on ESP32 B', 'N and K are sent to B with a command number. Only B calculates verdicts', c('rule')],
        ['IV', 'Queue with a capacity and a documented full-queue rule', 'Capacity 1 to 10,000. A full queue is a Fault', c('queue')],
        ['V', 'Cycle and inspection time set at run time', '10 ms to 1 hour. Both the fast and the slow case were run', c('queue')],
        ['VI', 'Idle, Running, Paused, Fault and a clear completion', 'State diagram and completion rule', c('states')],
        ['VII', 'Same number across protocols; delivery, acceptance and completion', 'Command 34 is shown on MQTT and TCP with the same number', c('ids')],
        ['VIII', 'A repeated command runs once', 'Repeats get the saved answer', c('ids')],
        ['IX', 'Detect lost devices and old data', 'Heartbeats, 3.5 s limit, safe state', c('safe')],
        ['X', 'MQTT login and command checks, with a log', 'Accounts, topic rights and refusals', c('mqtt')],
        ['XI', 'Simple simulation', 'Counters, timers and states only', c('production')],
    ], 'Project requirements', w=[7, 36, 43, 14])
    T('req2', ['Item', 'Milestone requirement', 'Section'], [
        ['M1.1', 'Framed USB serial with SLIP, ATR, CRC and sequence numbers', c('serial')],
        ['M1.2', 'Own messages over TCP with a length in front', c('tcpmsg')],
        ['M1.3', 'Full production batch with queue, states and completion', c('production')],
        ['M1.4', 'HTTP commands and WebSocket status', c('dash')],
        ['M1.5', 'Numbers, confirmations, limited retries, time limits, no double execution', c('ids')],
        ['M1.6', 'Captures, serial logs and a full batch', c('wire') + ', ' + c('evidence')],
        ['M2.1', 'Protocol for the inspection station, chosen and defended', c('choice')],
        ['M2.2', 'MQTT commands and status, with refusals', c('mqtt')],
        ['M2.3', 'Six protocols over the full test matrix, QoS 0 against QoS 1, Modbus write and read', c('results')],
        ['M2.4', 'Skipped, repeated, damaged and interrupted messages; a refused MQTT command', c('faults') + ', ' + c('mqtt')],
        ['M2.5', 'A protocol for each task', c('tasks')],
        ['Submission', 'Setup steps, diagrams, message lists, MQTT topics, Modbus map, CSV files, captures, plots', c('messages') + ', ' + c('setup') + ', ' + c('evidence')],
    ], 'Milestones and submission items', w=[13, 67, 20])
    T('req3', ['Bonus', 'Requirement', 'Section'], [
        ['1', 'Sleep after a sensor failure, a network drop or no activity, and safe return', c('sleep')],
        ['2', 'Two isolated networks', c('networks')],
        ['3', 'Encrypted data between ESP32 and gateway', c('encryption')],
        ['4', 'Wireless firmware updates', c('ota')],
        ['5', 'Interactive dashboard', c('dash')]], 'Bonus requirements', w=[13, 67, 20])

    S('system', 'The system')
    F('architecture', d.architecture(), 'Devices and links. Dashed blue: used instead of the direct link when B is on another network.')
    T('devices', ['Device', 'What it does', 'Code'], [
        ['ESP32 A, production', 'Makes numbered parts at the chosen speed and reports each one over USB', 'Production_ESP, C with ESP-IDF'],
        ['Gateway PC', 'Holds the queue, gives inspection jobs to B, keeps the states and counts, writes the logs, runs the benchmarks', 'Gateway, Python with FastAPI'],
        ['ESP32 B, inspection', 'Waits for the inspection time, calculates PASS or FAIL and returns it', 'Inspection_ESP, C with ESP-IDF'],
        ['Operator PC', 'Shows the line and sends commands', 'Dashboard, React; or an MQTT client'],
    ], 'The four devices', w=[23, 50, 27])
    P('''The gateway page can be opened from another PC on the same network. In Milestone 1 a second laptop ran a batch of 30 parts this way. The
    Milestone 2 tests used one laptop for both the gateway and the operator page.''')
    T('links', ['Link', 'Medium', 'Protocol', 'Why'], [
        ['A to gateway', 'USB cable, 115,200 baud', 'SLIP frames with ATR and CRC', 'Wired, and independent of Wi-Fi'],
        ['B to gateway', 'Wi-Fi', 'Our messages over TCP port 9000, encrypted', 'Fastest reliable option in our tests'],
        ['B to gateway, two networks', 'Internet', 'The same messages through an MQTT broker with TLS', 'B cannot be reached directly'],
        ['Operator to gateway', 'Local network', 'HTTP for commands, WebSocket for live status', 'Works in any browser'],
        ['Operator to gateway', 'Local network', 'MQTT port 18883 with a login', 'Several clients with different rights'],
        ['Gateway to B, benchmark', 'Wi-Fi', 'TCP 9001, UDP 9002, MQTT 18883, Modbus 502', 'Separate ports, used only for tests'],
    ], 'Links and protocols', w=[22, 19, 35, 24])
    H('modes', 'Two modes')
    F('modes', d.modes(), 'The mode can change only when nothing is running.')
    P('''Changing to Benchmarking closes both production links first. This frees the USB port of A and keeps production traffic out of the
    measurements. Batch commands are refused in this mode, over HTTP and over MQTT. All 15 live checks of the mode switch passed.''')

    H('software', 'The software')
    T('modules', ['Program', 'Main files', 'What they do'], [
        ['ESP32 A', 'atr.c, slip.c, serial_link.c', 'Build and check records, mark their start and end, send and receive bytes'],
        ['', 'controller.c, production.c', 'Handle commands and repeats, make parts at the right time'],
        ['ESP32 B', 'inspection.c', 'The N and K rule, jobs, repeats and heartbeats'],
        ['', 'network_benchmark.c, mqtt_benchmark.c', 'TCP, UDP, Modbus and MQTT tests'],
        ['', 'relay_link.c, relay.c', 'Encryption, and the link through the internet broker'],
        ['', 'firmware_update.c, firmware_flash.c, sleep_rules.c', 'Wireless update and deep sleep'],
        ['Gateway', 'system.py', 'States, queue, batch, jobs, Fault and continuing'],
        ['', 'server.py, mqtt_bridge.py, operator_login.py', 'Web page, WebSocket, MQTT commands and sign-in'],
        ['', 'relay_link.py, firmware.py, benchmark_mode.py', 'Encryption, updates and benchmarks from the page'],
        ['Dashboard', 'App.jsx, Line.jsx, Settings.jsx, Benchmark.jsx', 'The page, the picture of the line, settings and tests']], 'Main source files', w=[14, 44, 42])
    P('''HTTP and MQTT call the same functions in <code>system.py</code>. An operator command therefore follows the same rules on both ways. The gateway writes every event with its time to <code>events.jsonl</code> and one row for each part to a CSV file.''')
    H('stages', 'From Milestone 1 to Milestone 2')
    T('stagetab', ['Stage', 'What was built'], [
        ['Milestone 1, 18 November 2026', 'Station A over USB, station B over TCP, queue, states, the full batch, command numbers and repeats, and the first web page with HTTP and WebSocket'],
        ['Milestone 2, benchmarks', 'Six protocols measured with the same record, and the decision for the inspection station'],
        ['Milestone 2, operation', 'MQTT commands with a login, and the switch between the two modes'],
        ['Bonus features', 'Two networks, encryption, wireless updates, sleep mode, and the new dashboard with sign-in']], 'The stages of the project', w=[30, 70])

    S('production', 'Production mode')
    P('''The operator sets the number of parts, the time to make one part, the time to inspect one part, the rule (N and K) and the room in the
    queue. Pressing Start sends these to both stations. Then each part takes the path in {fig:job}.''')
    F('job', d.job(), 'The path of one part. The numbers 41 and 87 are examples.')
    F('running', ui('running'), 'A real batch on both boards. A has made 14 parts, 8 wait on the belt, B inspects part 26, and part 25 was just rejected.')
    H('rule', 'The inspection rule')
    P('''B rejects a part when <b>(part number + K) mod N = 0</b>. For example, with N = 5 and K = 2, part 8 is rejected because 8 + 2 = 10 can be
    divided by 5. Parts 9 to 12 pass, and part 13 is rejected.''')
    P('''N and K are not stored in the firmware. They arrive in a Configure command with its own number, and B confirms them. The gateway never
    calculates a verdict. It only records what B returns. In our tests we compared each verdict with the rule afterwards.''')
    H('states', 'The four states')
    F('states', d.states(), 'Operating states. Stop also takes a paused batch to Idle. Green: only when B alone was lost.')
    T('statetab', ['State', 'What happens', 'How it ends'], [
        ['Idle', 'No batch is open. Settings can change. B may sleep', 'Start'],
        ['Running', 'A makes parts and B inspects them, one at a time', 'All parts inspected, Pause, Stop or a problem'],
        ['Paused', 'A makes no parts. An inspection that already started may finish', 'Resume or Stop'],
        ['Fault', 'No parts are made and no new jobs are sent. The reason is shown', 'Stop, or by itself when only B was lost and is back'],
    ], 'What each state means', w=[12, 55, 33])
    P('''<b>A batch is complete</b> only when the number of parts made, the number inspected and the target are equal, the queue is empty and
    accepted + rejected gives the same number. The last part leaving A is not enough.''')
    H('queue', 'The queue')
    P('''The queue counts waiting parts, not the part inside B. <b>If a new part does not fit, the line goes to Fault.</b> The project allows
    either this or making A wait. We chose Fault so that an overload is never hidden. The line stops, the operator sees the reason, and the part
    that did not fit is in the record.''')
    F('batches', svg('batches'), 'Two real batches over the internet link. Left: 50 parts, one every 0.5 s, inspection 0.3 s. Right: one every 0.5 s, inspection 0.8 s, room for 10.')
    P('''The right graph shows production faster than inspection. B needed about 1.04 s for each part and A made one every 0.5 s, so the queue
    grew until part 20 did not fit. When inspection is faster, the queue stays almost empty, as in the first case of {tab:accept}.''')
    T('accept', ['Case', 'Settings', 'Result'], [
        ['Inspection faster', '12 parts, 200 ms, inspection 50 ms, N=5, K=0', '10 accepted, 2 rejected'],
        ['Production faster, enough room', '12 parts, 80 ms, inspection 180 ms, N=3, K=1, room 16', '8 accepted, 4 rejected'],
        ['Pause and resume', '20 parts, 120 ms, inspection 150 ms, N=7, K=3', '17 accepted, 3 rejected'],
        ['Stop', 'Stopped during a batch of 100', 'Idle, marked Aborted, no late result counted'],
        ['Queue full', '50 ms, inspection 400 ms, room 2', 'Fault, batch marked incomplete'],
        ['New rule after a Fault', '12 parts, 180 ms, inspection 70 ms, N=4, K=2, room 16', '9 accepted, 3 rejected'],
    ], 'Six production cases. All passed on the first boards, and again after both boards were replaced', w=[27, 45, 28])
    H('ids', 'Numbers, three events and repeats')
    P('Every command and job has a number that only goes up. We report three separate events for each and never join them into one "success".')
    T('events', ['Event', 'Meaning', 'What it does not mean'], [
        ['1. Delivery', 'The message arrived at the station', 'That it is valid'],
        ['2. Acceptance', 'The station checked it and will do it, or says why not', 'That the work is done'],
        ['3. Completion', 'The work is done. For a job, this carries PASS or FAIL', '']], 'The three events', w=[18, 52, 30])
    F('sameid', ws('sameid'), 'One command on two protocols. Packet 267 is Configure with number 34 over MQTT. Packet 301 is the TCP message to B with the same number (00 00 00 22 in hex, which is 34). Packets 302, 303 and 305 are the three events from B, and 310 is the completion over MQTT.')
    P('''<b>Repeats.</b> If no answer arrives, the sender repeats the same bytes with the same number, four times at most. The station remembers
    its last command and result. A repeat gets the saved answer, and the work is not done again. An older number, or the same number with other
    content, is refused.''')
    F('duplicate', ws('duplicate'), 'The same Start is sent twice (336 and 382). The second answer (408) repeats the first result and is marked as a duplicate. The batch started once.')
    H('safe', 'Lost devices and old data')
    T('limits', ['Check', 'Limit', 'What happens'], [
        ['Heartbeat from gateway to A', 'Sent every 0.5 s', 'A stops after 3 s without one during a batch'],
        ['Heartbeat from gateway to B', 'Sent every 0.5 s', 'B stops its work after 3 s without one'],
        ['Status from A or B', 'Sent every 1 s', 'After 3.5 s the gateway goes to Fault'],
        ['Part message from A', 'Repeated every 0.5 s, 4 times at most', 'Then A goes to Fault'],
        ['Command to A', 'Repeated every 0.75 s, 4 times at most', 'Then the link is closed. No success is reported'],
        ['Result of an inspection', 'Inspection time plus a reserve', 'A late result cannot count for a stopped batch'],
        ['Restart of a station', 'A new random start number', 'Messages from before the restart are refused'],
    ], 'Time limits', w=[30, 32, 38])

    S('messages', 'Message specifications')
    P('All numbers with more than one byte are sent with the high byte first (big-endian).')
    H('atr', 'The Application Test Record (ATR)')
    F('frames', d.frames(), 'The ATR and how each protocol carries it, for a payload of 64 bytes. Yellow: added by our framing or by the protocol. The headers of IP, TCP and UDP are not shown.')
    P('''Payload byte <i>i</i> is (seq + <i>i</i>) mod 256, so the receiver can build the expected payload itself and compare. The CRC is CRC-16/CCITT
    with start value 0xFFFF, over the header and the payload. It finds accidental damage. It is not a protection against attackers.''')
    H('serial', 'USB serial between A and the gateway')
    P('''The line runs at 115,200 baud, 8 data bits, no parity, 1 stop bit. A serial line is only a stream of bytes, so SLIP marks where a record
    starts and ends with the byte C0. If C0 is inside the record it is sent as DB DC, and DB is sent as DB DD. In production the ATR has
    test_id 0 and its payload is one of these messages:''')
    T('serialmsg', ['Type', 'Name', 'Fields'], [
        ['1', 'Status', 'state, start number, batch, parts made, last command'],
        ['2', 'Command', 'start number, command number, batch, operation, two values'],
        ['3', 'Command event', 'start number, command number, event (1 to 3), result, state'],
        ['4', 'Part', 'start number, batch, part number (64 bits), count, last part yes/no'],
        ['5', 'Part confirmed', 'start number, batch, part number'],
        ['6', 'Heartbeat', 'start number']], 'Messages on the USB link. Operations: Configure, Start, Pause, Resume, Stop', w=[9, 23, 68])
    H('tcpmsg', 'TCP between B and the gateway')
    P('''TCP is also a stream, so each message starts with its length in two bytes. A receiver must accept a message in several pieces, or several
    messages in one piece. On the encrypted link these messages are inside the encrypted part (section {sec:encryption}).''')
    T('tcpmsgs', ['Type', 'Name', 'Fields'], [
        ['16', 'Configure', 'start number, command number, batch, inspection time, N, K'],
        ['17', 'Inspect', 'start number, job number, batch, part number (64 bits)'],
        ['18', 'Reply', 'start number, command or job number, event (1 to 3), result, verdict, part number'],
        ['19', 'Heartbeat', 'start number'],
        ['20', 'Status', 'state, start number, batch, last number, inspection time, N, K'],
        ['21', 'Reset', 'start number, command number'],
        ['22 to 27', 'Firmware update', 'version, begin, data block with its position, finish, reply'],
        ['28 to 30', 'Sleep', 'settings, confirmation, notice before B sleeps with the reason and time']], 'Messages on the inspection link', w=[12, 23, 65])
    H('topics', 'MQTT topics')
    T('topictab', ['Topic', 'From', 'To', 'QoS', 'Content'], [
        ['mct431/operator/command-id', 'operator', 'gateway', '1', 'Asks for a new command number'],
        ['mct431/operator/command', 'operator', 'gateway', '1', '{"cmd_id":34, "action":"start", "values":{}}'],
        ['mct431/operator/reply', 'gateway', 'operator, viewer', '1', 'One message for each event, or a refusal with the reason'],
        ['mct431/operator/status', 'gateway', 'operator, viewer', '0', 'State, counts and fault, every second. Retained'],
        ['mct431/operator/gateway', 'gateway', 'operator, viewer', '1', 'online, or offline as last will. Retained'],
        ['mct431/operator/rejected', 'broker', 'gateway', '1', 'Refused logins and topics'],
        ['mct431/bench/q0/request, reply', 'gateway, B', 'B, gateway', '0', 'ATR for the benchmark'],
        ['mct431/bench/q1/request, reply', 'gateway, B', 'B, gateway', '1', 'ATR for the benchmark'],
        ['mct431/link/&lt;name&gt;/to-b, from-b', 'gateway, B', 'B, gateway', '1', 'Encrypted messages between two networks'],
    ], 'Topics. The last one is on the internet broker, the others on the gateway PC', w=[32, 13, 15, 6, 34])
    P('Commands use QoS 1 because they must not be lost. Status uses QoS 0 because a newer one follows within a second.')
    H('modbus', 'Modbus register map')
    P('''B is the Modbus server on port 502 with unit number 1. The gateway is the client. We designed two blocks of holding registers, one to write
    the record and one to read the checked result.''')
    T('regs', ['Register', 'Access', 'Content'], [
        ['0', 'write', 'test_id'], ['1 to 2', 'write', 'seq, high half first'], ['3', 'write', 'payload_len in bytes'],
        ['4 onward', 'write', 'payload, two bytes in each register, then the CRC in the last one. The last register is 12, 36 or 68 for 16, 64 or 128 bytes'],
        ['100', 'read', '<b>Status:</b> 0 nothing yet, 1 record valid, 2 record refused'],
        ['101', 'read', 'test_id'], ['102 to 103', 'read', 'seq'], ['104', 'read', 'payload_len'], ['105 to 169', 'read', 'payload, then CRC. Zero after a refused record']],
      'Register map', w=[16, 12, 72])
    P('''<b>Handshake.</b> The gateway writes the record with function 16 and reads from register 100 with function 3. A successful write means only that
    the registers arrived. The gateway counts a success only when the status is 1 and test_id and seq match the request, so an old result is never
    taken as new. Each connection has its own result block that starts at zero.''')
    P('''Wrong functions get exception 01, wrong addresses 02 and wrong lengths 03. We tested every rule on the real board: 13 of 13 checks passed.''')

    S('operator', 'Operator interface')
    H('dash', 'Dashboard, HTTP and WebSocket (bonus 5)')
    P('''The dashboard is a React page that the gateway serves. Buttons send HTTP requests with a command number. The live status arrives over a
    WebSocket, so the page does not have to ask again and again.''')
    F('login', ui('login', '1211/800'), 'Sign-in. The password is stored only as a scrypt hash. After five wrong tries the gateway waits 30 seconds.')
    P('''<b>The picture of the line shows real data.</b> Each box is a real part with its number. It waits on the belt, is scanned in B, and goes to the
    accepted or the rejected crate. The tower light shows the state: green for Running, yellow for Paused, red for Fault and blue for Idle. B
    closes its eyes when it sleeps. Only the buttons that make sense at the moment are shown.''')
    T('dashparts', ['Part of the page', 'What it is for'], [
        ['Live status', 'Both stations and the gateway: connected, awake or asleep, encrypted, firmware version'],
        ['Latest parts', 'Part number, job number and result'],
        ['What happened', 'Every event with its time. Delivery, acceptance and completion are shown separately'],
        ['Settings', 'Batch and rule, stations, sleep mode, wireless update, sound'],
        ['Benchmarking', 'All six protocol tests and their results'],
        ['Sound', 'Music while parts are made and a tune when B falls asleep. Both can be turned off']], 'Parts of the dashboard', w=[25, 75])
    F('asleep', ui('asleep', '1192/528'), 'B sleeps because there was no work for 30 seconds. Starting a batch wakes it.')
    H('mqtt', 'MQTT with a login')
    P('''MQTT is a second way to operate the line. It uses the same checks, states and command numbers as the web page. There are two accounts for
    people: <b>operator</b> may send commands, and <b>viewer</b> may only watch. The broker checks passwords against Argon2 hashes and checks the
    rights for every topic.''')
    T('refusals', ['Test on the running system', 'Refused by', 'Answer'], [
        ['Wrong password, unknown account, no login', 'Broker', 'Not authorized'],
        ['Viewer logs in with the client name of the gateway', 'Broker', 'Not authorized. The gateway stays connected'],
        ['Viewer sends Stop', 'Broker', 'Not forwarded, and reported to the gateway'],
        ['Text that is not JSON', 'Gateway', 'Malformed: Invalid JSON'],
        ['Command without a number', 'Gateway', 'Malformed: cmd_id: Field required'],
        ['Text instead of a number', 'Gateway', 'Malformed: values.target should be an integer'],
        ['Start before Configure', 'Gateway', 'Configure before Start']], 'Unauthorized and malformed commands. All were refused and logged', w=[44, 14, 42])
    F('refused', ws('login'), 'A login with a wrong password. The broker answers with return code 5, not authorized (64), and reports it to the gateway (69), which writes it to the log.')
    F('malformed', ws('malformed'), 'A command that is not valid JSON (137) is refused with the reason (143). The same happens to a command without a number (157 and 163).')

    S('method', 'How we benchmarked')
    P('''The gateway sends one ATR and starts a timer. The ESP32 checks the length, the CRC and every payload byte, and sends the same record back. The
    gateway checks the answer in the same way and stops the timer. Both times come from the same monotonic clock on the gateway, so the clocks of two
    devices are never compared.''')
    T('matrix', ['Setting', 'Values'], [
        ['Protocols', 'TCP, UDP, MQTT QoS 0, MQTT QoS 1, Modbus TCP (ESP32 B, Wi-Fi) and USB serial (ESP32 A, cable)'],
        ['Payload', '16, 64 and 128 bytes'], ['Speed', '10 and 50 messages per second'], ['Messages', '500 in each run'],
        ['Repeats', '3 normal runs and 3 runs with planned faults for each combination'],
        ['Total', '36 runs for each protocol, 216 runs, 108,000 planned messages'],
        ['Speed reached', f'{RATE10} messages/s at 10, and {RATE50} at 50. The lower values include the planned pause']], 'Test matrix', w=[20, 80])
    P('''<b>Order of the tests.</b> In an earlier series each protocol was measured on a different day. TCP alone changed from 98.3% to 100% on time between two
    such days, so days could not be compared fairly. We therefore repeated all five Wi-Fi protocols in one session on 23 December 2026. Each combination
    ran with all five protocols directly after each other, and the order changed each time. The graphs in this report use that session.''')
    H('differ', 'What the protocols do differently')
    T('differtab', ['Protocol', 'Connection', 'If a message is lost', 'Confirmation', 'What it means for us'], [
        ['USB serial', 'Cable, no network', 'Nothing. Our program has to notice', 'None', 'We add SLIP to find the start and end, and a CRC to find damage'],
        ['TCP', 'Three packets first', 'Sent again automatically, in order', 'For bytes', 'We add the length, because TCP does not keep messages apart'],
        ['UDP', 'None', 'It is gone', 'None', 'One packet is one message. Very simple and fast'],
        ['MQTT QoS 0', 'TCP and a login at a broker', 'TCP repeats it, but it is gone if the connection breaks', 'None', 'Sender and receiver do not need to know each other'],
        ['MQTT QoS 1', 'TCP and a login at a broker', 'Sent again until confirmed, so it can arrive twice', 'PUBACK on each step', 'Our program must recognize repeats'],
        ['Modbus TCP', 'TCP', 'TCP repeats it', 'An answer to every request', 'The client always asks. The server cannot report by itself']], 'The six protocols compared', w=[13, 17, 24, 17, 29])
    H('measure', 'What we measured')
    T('metrics', ['Measurement', 'How it is calculated'], [
        ['Round trip (RTT)', 'From just before sending until the complete, correct answer is received, in ms'],
        ['Median, 95th percentile', 'Half of the answers are faster than the median, and 95% are faster than the 95th percentile'],
        ['Standard deviation', 'How far the round trips are spread, in ms'],
        ['Jitter', 'Average difference between one round trip and the next, in ms'],
        ['Goodput', 'Correct payload bytes per second, without headers, repeats and duplicates'],
        ['On time', 'Correct answer within 1 second. The record that we damage on purpose is not counted'],
        ['Late, lost', 'Late: a correct answer after 1 second. Lost: no answer at all'],
        ['Recovery time', 'From closing the connection to the first correct answer afterwards. It includes our planned pause of 0.25 s']], 'Measurements', w=[25, 75])
    T('faultplan', ['Message', 'Planned fault', 'Expected result'], [
        ['100', 'Not sent', 'The gap is seen'], ['200', 'Sent twice', 'Two answers. Only one counts'],
        ['300', 'One payload bit changed after the CRC was calculated', 'The ESP32 refuses it'],
        ['400', 'Connection closed before it, then a pause of 0.25 s', 'The test connects again and continues']], 'Planned faults, the same in every fault run', w=[13, 50, 37])
    P('''<b>What is measured for MQTT.</b> The round trip ends when the answer of the program on B arrives, not when the broker confirms the message.
    <b>For Modbus</b>, it covers both transactions: the write and the read of the checked result.''')
    F('benchui', ui('benchmark', '1192/540'), 'Benchmarking mode on the dashboard after a USB test on the real board: 500 of 500 on time.')

    S('results', 'Benchmark results')
    P('''<b>How to read {fig:overview}.</b> Left: dots further to the left are faster. The scale is logarithmic, so each step is a multiple of the one before. Middle: dots at 100% are perfect runs, and dots further left are runs where the Wi-Fi was interrupted. Right: the time until messages flowed again after we closed the connection.''')
    F('overview', svg('overview'), 'Five Wi-Fi protocols on the same board in the same session. Each dot is one run of 500 messages.')
    T('main', ['Protocol', 'Median', '95%', 'Std. dev.', 'Jitter', 'On time, normal', 'On time, faults', 'Late', 'Lost', 'Recovery'], MAIN,
      'Results for each protocol. Times in ms, recovery in s. Median: all 36 runs. 95%, standard deviation and jitter: median of the 18 normal runs', cls='num')
    P('''<b>TCP and UDP are the fastest and are level.</b> UDP was faster in 24 of 36 combinations, but typically by less than 1 ms. <b>TCP was faster than Modbus TCP and both MQTT modes in
    all 36 combinations.</b> The reasons are visible in the captures: MQTT messages go through a broker, and Modbus needs a write and a separate read.''')
    H('bycondition', 'Effect of size and speed')
    F('conditions', svg('conditions'), 'Median and 95th percentile for each combination, normal runs. The number is the median in ms.')
    P('''Over Wi-Fi the payload size makes almost no difference, because even 128 bytes need very little air time. Waiting for the radio takes longer than sending. Over USB the size
    decides everything: 7 ms, 16 ms and 27 ms. A record of 128 bytes needs at least 12.2 ms in each direction at 115,200 baud, which is 24.3 of the 27 ms.''')
    P('''The speed of 10 or 50 messages per second made no clear difference. All protocols can carry this load.''')
    H('spread', 'How steady the times are')
    F('distribution', svg('distribution'), 'Share of requests answered within a given time, normal runs. USB has three steps, one for each payload size.')
    F('variability', svg('variability'), 'Slowest 5%, spread and jitter. Lower is steadier. Grey: USB serial.')
    P('''In {fig:distribution}, a curve further to the left means faster answers, and a steep curve means that the times are similar. The flat parts on the right of MQTT QoS 1 and Modbus TCP are the Wi-Fi interruptions.''')
    P('''USB is slower than TCP at large sizes but very steady, with a jitter of only 0.16 ms. A cable has no other users. On Wi-Fi the times change with
    the radio, and TCP was the steadiest Wi-Fi protocol here.''')
    H('good', 'Goodput')
    F('goodput', svg('goodput'), 'Correct payload per second at 50 messages/s. The axes do not start at zero.')
    P('''Every protocol reached the expected goodput in normal runs, because our load is far below what the links can carry. Fault runs are about 3% lower because of the pause. So
    goodput does not separate the protocols at these speeds. <b>Overhead does</b>, as {tab:overhead} shows.''')
    T('overhead', ['Protocol', 'Packets on Wi-Fi for one record', 'Bytes in total', 'Compared with UDP'], [
        ['UDP', '2: request, answer', '232', '100%'], ['TCP', '2: request, answer', '260', '112%'],
        ['MQTT QoS 0', '2: publish to B, publish from B', '308', '133%'],
        ['Modbus TCP', '4: write, read, write answer, read answer', '412', '178%'],
        ['MQTT QoS 1', '4: two publishes and two confirmations', '428', '184%']],
      'Packets for one 64-byte record and its answer, read from the Wireshark capture. Frame sizes include all headers. Empty TCP confirmations and the way between gateway and broker are left out', w=[17, 45, 17, 21])
    H('errors', 'Errors')
    T('errortab', ['Protocol', 'Undamaged records sent', 'On time', 'Late', 'Lost', 'Unplanned repeats', 'Out of order', 'Wrong content'], ERR, 'Error counts over all 36 runs. The planned faults are not counted here', cls='num wide')
    P('''No protocol delivered a wrong record as correct, and nothing arrived out of order. All 108 damaged records were refused: the ESP32 found the changed bit in
    every one.''')
    P('''<b>The on-time numbers are not a ranking.</b> Most losses come from 15 short interruptions of the Wi-Fi link that hit whichever protocol was running. Nine of
    them happened while the laptop's Wi-Fi card changed its access point. By chance we would expect about 0.4. We could not explain the other six. TCP met no long interruption in this session, but in
    an earlier TCP series on 11 December, 581 answers were late.''')
    F('interruption', svg('interruption'), 'The worst normal run of three protocols during a Wi-Fi interruption.')
    P('''Each dot in {fig:interruption} is one request. A falling line means that many requests waited for the same moment: the first one waited longest, and the last one only a little.''')
    P(f'''The protocols react differently to the same problem, and this is a real difference between them:''')
    H('', '', ul=['<b>UDP forgets.</b> 16 messages in a row were lost. The next ones were on time again.',
        '<b>TCP-based protocols catch up.</b> Nothing was lost, but messages piled up and arrived up to 4 s late with Modbus. It took about five seconds until the times were normal.',
        '<b>MQTT QoS 1 suffered most.</b> Its slowest answer took 10.4 s, and it produced 113 repeats that we did not plan.'])
    H('faults', 'Planned faults and recovery')
    F('recovery', svg('recovery'), 'Time from the disconnect to the first correct answer, 18 fault runs for each protocol.')
    P('''All 108 interruptions recovered. UDP needs no new connection and is the fastest. TCP and Modbus need a new handshake of three packets. MQTT also has to log in and subscribe again. In two of the 18 QoS 1 runs, recovery
    took more than one second.''')
    P('''In three USB runs with 128 bytes, message 399 also had no answer. We closed the port 20 ms after sending it, but the answer needs 27 ms. This comes from our test and is not a line error.''')
    H('qos', 'MQTT QoS 0 against QoS 1')
    T('qostab', ['', 'QoS 0', 'QoS 1'], QOS, 'The two MQTT modes in the same session', w=[40, 30, 30])
    P('''QoS 1 confirms each step: gateway to broker, and broker to B. It does not confirm that the program on B accepted the data. {fig:qos1bad} shows this. B confirms a damaged record with PUBACK, because the MQTT message
    itself arrived, and then our program refuses its content. <b>This is why our commands have their own acceptance and completion messages.</b>''')
    P('''QoS 1 may also deliver a message twice, so each command needs a number and must be safe to receive again. In our tests QoS 1 cost about 3 ms more and was less steady after interruptions. It is
    useful for commands, where one lost message matters more than a few milliseconds.''')
    H('limitsb', 'Limits of these measurements')
    P('''One board, one Wi-Fi network and one evening. The laptop ran the gateway and the MQTT broker. Three repeats for each combination are enough for typical times but not to compare rare errors. USB
    serial goes to a different board over a different medium, so we report it separately.''')

    S('wire', 'The protocols in Wireshark')
    P('''These are screenshots of our own captures. The green line in each picture is our comment on the selected packet. In the benchmark capture, 192.168.1.47 is the gateway and 192.168.1.60 is ESP32 B. We wrote over the MQTT passwords
    in the saved files.''')
    F('tcp', ws('tcp'), '<b>TCP.</b> Packets 1 to 3 open the connection. Packet 4 carries the first record and 5 the answer, 8.9 ms later. On the right are the raw bytes: length 00 4A (74), test_id, seq 0, length 00 40 (64), the payload 00 01 02 … and the CRC A2 6D.')
    F('reconnect', ws('reconnect'), '<b>TCP disconnect and recovery.</b> The connection closes (834 to 837). After the pause a new one opens from another port (838 to 840), and the first record is answered in 842.')
    F('udp', ws('udp'), '<b>UDP.</b> There is no handshake. The first packet already carries the record, and the answer follows 5.6 ms later. The packet is 14 bytes smaller than with TCP.')
    F('mqttlogin', ws('mqttlogin'), '<b>MQTT login and QoS 0.</b> The gateway logs in (2083, 2085) and subscribes (2087, 2089). Then one record travels in four steps: gateway to broker (2091), broker to B (2093), B to broker (2094), broker to gateway (2095).')
    F('qos1', ws('qos1'), '<b>MQTT QoS 1.</b> Every publish now has a confirmation, PUBACK. B confirms the message in 5192 and sends the real answer 3.3 ms later in 5193.')
    F('qos1bad', ws('qos1bad'), '<b>A confirmation is not a success.</b> Record 300 was damaged on purpose. B still confirms it with PUBACK (9385), but no answer follows.')
    F('modbus', ws('modbus'), '<b>Modbus TCP.</b> The write (12194) and the read (12195) are sent directly after each other. The write is confirmed in 12197. The result in 12200 has status 1 in register 100: the record is valid.')
    F('modbusbad', ws('modbusbad'), '<b>Modbus TCP with a damaged record.</b> The write is confirmed as usual (13957). Only register 100 shows the truth: status 2, record refused, and the rest is zero.')
    P('USB serial does not appear in Wireshark. Its log holds every byte. These are three moments of one run:')
    T('seriallog', ['Time', 'Direction', 'Bytes on the line'], [
        ['0.2 ms', 'to A', '<code>C0 3A66 00000000 0040 000102…3E3F A51C C0</code>'],
        ['16.1 ms', 'from A', '<code>C0 3A66 00000000 0040 000102…3E3F A51C C0</code>'],
        ['4001.1 ms', 'to A', '<code>C0 3A66 000000C8 0040 C8C9CA…DADBDDDC…0607 701A C0</code><br>Record 200. Its payload contains the byte DB, which SLIP sends as DB DD'],
        ['6000.6 ms', 'to A', '<code>C0 3A66 0000012C 0040 2D2D2E…6A6B 5C8C C0</code><br>Record 300. The first payload byte should be 2C and is 2D: one changed bit. A sends no answer'],
    ], 'USB serial log with SLIP bytes (C0), test_id, seq, length, payload and CRC', w=[14, 14, 72])

    S('choice', 'Our protocol choice')
    P('''The project allows Modbus TCP, MQTT QoS 1 or our own TCP messages between the inspection station and the gateway. <b>We kept our own TCP messages.</b>''')
    T('choicetab', ['', 'Our messages over TCP', 'MQTT QoS 1', 'Modbus TCP'], [
        ['Median reply time', '<b>7.4 ms</b>', '16.3 ms', '10.8 ms'],
        ['Bytes on Wi-Fi for one record', '<b>260</b>', '428', '412'],
        ['Slowest recovery', '<b>0.30 s</b>', '1.86 s', '0.32 s'],
        ['Extra program needed', '<b>None</b>', 'Broker', 'None'],
        ['Knowing that a job is finished', '<b>B sends the result by itself</b>', 'Needs our own message as well', 'The gateway has to keep asking'],
        ['Message with a 64-bit part number', '<b>Any layout</b>', 'Any layout', 'Split over 16-bit registers']], 'Comparison for commanding an inspection', w=[28, 26, 23, 23])
    P('''<b>Why the time matters.</b> B inspects one part at a time, so the time on the network is added to every inspection. A shorter reply time means more parts per minute.''')
    P('''<b>What TCP does not do.</b> TCP makes sure that bytes arrive in order. It does not know if a job is finished, if data is old, or if a command came twice. Our messages add this: job numbers, three separate events, heartbeats and
    protection against repeats.''')
    P('''<b>Against MQTT QoS 1.</b> It would add a broker that can fail, doubles the reply time and still needs our own completion message. <b>Against Modbus.</b> It fits when a PLC has to read the station, but the gateway would have to ask
    repeatedly if a result is ready.''')
    P('We base this on reply time, overhead and simplicity. We do not base it on the on-time percentages, because the Wi-Fi interruptions hit the protocols by chance.')
    H('tasks', 'A protocol for each task')
    T('tasktab', ['Task', 'Our recommendation', 'Reason'], [
        ['Commanding an inspection', 'Our messages over TCP', 'Fast, in order, and a lost connection is noticed'],
        ['Reporting parts from station A', 'USB serial', 'Steadiest times, and independent of Wi-Fi'],
        ['Streaming counts or sensor values', 'UDP', 'Fast, and an old value is not worth sending again'],
        ['Operator status', 'MQTT QoS 0, or WebSocket in a browser', 'Many viewers. A newer status replaces a lost one'],
        ['Operator commands', 'MQTT QoS 1, or HTTP in a browser', 'Logins and rights for each topic. A few milliseconds do not matter to a person'],
        ['Connecting a PLC or SCADA system', 'Modbus TCP', 'Standard registers that such systems already read'],
        ['Reaching a station on another network', 'MQTT QoS 1 with TLS', 'Both sides connect outward, so hotspots do not block it']], 'Recommended protocols', w=[31, 30, 39])

    S('bonus', 'Bonus features')
    P('The fifth bonus item, the dashboard, is in section {sec:dash}.')
    H('sleep', 'Sleep mode and safe return (bonus 1)')
    P('B goes into deep sleep when it cannot do useful work. Its processor and radio are off, so it saves power and sends nothing.')
    T('sleeptab', ['Reason', 'B sleeps', 'How long', 'How it returns'], [
        ['No activity', 'After 5 minutes without a batch. The time can be changed', '30 s', 'Waits up to 10 s for the gateway, then sleeps again. Starting a batch wakes it'],
        ['Sensor failure', 'At once', '15 s', 'Asks the gateway if the sensor works again'],
        ['Network drop', 'After 20 s without Wi-Fi', '10, 20, then 30 s', 'Looks for its network. Seen once, see section {sec:openpoints}']], 'When B sleeps', w=[17, 32, 16, 35])
    P('''The project has no real sensor, so the operator switches the sensor failure on in Settings. Everything after that is real: B gets the message, stops, sleeps and checks again.''')
    F('sleepline', d.sleep(), 'A sensor failure during a batch. Times are not to scale.')
    P('<b>The batch continues with the same part.</b> This is how it works:')
    H('', '', ol=['The gateway loses B and goes to Fault. It keeps all results and the queue, and it pauses A.',
        'When B is back, it has forgotten the batch. The gateway sends it the batch number, the inspection time, N and K again.',
        'The part that was inside B had no result yet, so it is inspected again with a new job number. No part is skipped or counted twice.',
        'A continues. If the operator had paused the batch before, it stays paused.'])
    F('fault', ui('fault', '1192/825'), 'A sensor failure on the running boards, set by the operator, at 5 of 20 parts. Part 390 is still inside B. After the repair, this batch continued with part 390 and finished with 15 accepted and 5 rejected.')
    T('sleepres', ['Check on the real boards', 'Result'], [
        ['Limit of 20 s without activity', 'Asleep after 20.0 s, then awake for about 13 s in every 43 s'],
        ['Batch paused longer than the limit', 'B stays awake, and the batch completes'],
        ['Sensor failure during a batch of 60', 'Line stopped after 0.2 s. No part was made or inspected during three sleeps'],
        ['Sensor repaired', 'The batch continued after 16.8 s at part 6, and all 60 were correct'],
        ['B restarted during a batch', 'Continued after 9.3 s, and 20 of 20 were correct'],
        ['Stop while the batch waits', 'The batch ends and does not come back'],
        ['Packets from B while it sleeps', 'None, in all sleeps that we checked']], 'Sleep and recovery tests', w=[42, 58])
    F('wssleep', ws('sleep'), 'Sleep seen from the network. B announces its sleep (122) and closes the link (126). The gateway tries to reach it and gets no answer (128). B is back 15.5 s later (137), learns that the sensor is still broken, and sleeps again (180). After the repair it stays awake (275).')
    H('networks', 'Two isolated networks (bonus 2)')
    P('''A phone hotspot blocks connections from outside, so the gateway cannot reach B on another network. But every hotspot allows connections going out. Both sides therefore connect outward to an MQTT broker on the internet, and the broker passes the messages on.''')
    F('netdia', d.networks(), 'The gateway and B on different networks.')
    P('''The messages are the same as on the direct link, with the same numbers and the same three events. The operator chooses the way in Settings. The direct link stays our normal choice because it is faster.''')
    F('hotspot', ws('hotspot'), 'The gateway on house Wi-Fi tries to reach B on the hotspot directly (3) and again (4), without an answer. From packet 10 on, the encrypted link to the internet broker works.')
    T('netres', ['Check', 'Result'], [
        ['Direct connection to B', 'No answer, as expected'],
        ['Batch of 20, B on a phone hotspot', '20 of 20 correct'],
        ['Hotspot turned off during a batch, then on', 'Fault, no more parts. A new batch worked after Stop'],
        ['Later test: B restarted during a batch of 50', 'The batch continued by itself after 14.1 s: 40 accepted, 10 rejected, all correct ({fig:batches})'],
        ['Time until B confirms a job', 'Direct 9.4 ms, internet 138 ms on one network and about 230 ms with B on the hotspot']], 'Tests with two networks', w=[42, 58])
    P('''Over the internet each part takes about 0.24 s longer than the inspection time. If A is faster than that for long enough, the queue fills. The operator should then choose more room in the queue or a slower production.''')
    H('encryption', 'Encryption (bonus 3)')
    P('''All inspection messages between B and the gateway are encrypted with <b>AES-256-GCM</b>, on the direct link and on the internet link. The internet link also uses TLS to the broker, so
    the messages are encrypted twice and the broker cannot read them.''')
    F('session', d.session(), 'Start of an encrypted connection.')
    P('''Both sides know a secret key of 32 random bytes, which B receives once over USB. The key itself is never sent over the network. Each connection uses new random numbers, so it gets new keys, and a recording of an old connection is useless. The counter must always go up, so a repeated message is refused. The tag shows if
    even one bit was changed.''')
    F('encrypted', ws('encrypted'), 'The first encrypted message (29). The bytes on the right start with the length, type 03, the session and the counter. After that nothing is readable. Compare this with {fig:sameid}, recorded before encryption, where command number 34 can be read in the bytes.')
    T('encres', ['Attack or check on the real board', 'Result'], [
        ['Send a command without encryption', 'No answer, connection closed'], ['Use a wrong key', 'No answer, connection closed'],
        ['Record a connection and send it again', 'No command accepted'], ['Change one bit on the way', 'Connection closed'],
        ['Connect and say nothing', 'Disconnected after 5 s'],
        ['Search the capture for all inspection messages', 'None found. The same search finds all 39 in an older capture without encryption'],
        ['Time until B confirms a job', '9.4 ms, and 15.8 ms in a second run. Without encryption it was about 10 ms']], 'Encryption tests: 9 of 9 passed', w=[42, 58])
    F('attacks', ws('attacks'), 'The attacks in one capture: a command without encryption (4), silence (12), a wrong key (19) and a replayed recording (66 to 68). B closes the connection each time.')
    P('''The benchmark ports are not encrypted on purpose. They carry only test records, and encryption would change what we measure.''')
    H('ota', 'Wireless firmware updates (bonus 4)')
    P('''The operator chooses a firmware file in Settings, and the gateway sends it to B over the encrypted link. No USB cable is needed, and it also works between two networks. B has two places for firmware. The new version is always
    written to the place that is not in use.''')
    F('otadia', d.ota(), 'A wireless update and what happens if it goes wrong.')
    T('otares', ['Check on the real board', 'Result'], [
        ['Update on the same network, 1 MB', '39.5 s including the restart'], ['Update through the internet', '143.2 s including the restart'],
        ['Firmware for station A, or a damaged file', 'Refused by the gateway, and also by B'], ['Update during an inspection', 'Refused'],
        ['Gateway disappears or B is reset halfway', 'The old version keeps running'],
        ['New version crashes at the start', 'Old version back after 19.5 s'], ['New version never joins Wi-Fi', 'Old version back after 139.8 s'],
        ['Batch of 20 after each case', 'All correct']], 'Update tests: 28 of 28 passed', w=[42, 58])
    F('wsota', ws('ota'), 'A real update. The gateway announces the file (23), sends 1,012 encrypted blocks (25 to 3003), and B checks the result (3018) and restarts. In packet 3037 it reports the new version 1.2.0.')

    S('testing', 'Testing')
    P('''We used three kinds of tests: automated tests without boards, scripts that operate the real boards and check the results, and tests by hand on the dashboard. The automated tests also compile the C code of the boards and run it on the PC.''')
    T('tests', ['Test', 'Result'], [
        ['Automated tests', '143 of 143'], ['Production cases on both boards', '6 of 6, repeated after both boards were replaced'], ['Mode switch and all six tests from the page', '15 of 15'],
        ['MQTT commands and refusals', '17 of 17'], ['Modbus register map', '13 of 13'], ['Encryption', '9 of 9'], ['Internet link', '11 of 11'],
        ['Wireless update', '28 of 28'], ['Sleep mode', '25 of 25'], ['Batch continues after a failure', '11 of 11']], 'Test results', w=[60, 40])
    H('problems', 'Problems we found and fixed')
    T('problemtab', ['Problem', 'Cause', 'Solution'], [
        ['MQTT QoS 1 needed 107 ms', 'Small packets were held back to join them (Nagle\'s algorithm) on B and in the broker', 'Turned off at both ends. In a trial the median fell to between 15 and 18 ms. We measured everything again'],
        ['A refused login could disconnect the gateway', 'The MQTT broker library replaced the old session before it checked the password', 'The password is checked first'],
        ['Protocols could not be compared fairly', 'Each one was measured on another day', 'All five in one session, in changing order'],
        ['B could sometimes not be woken', 'It kept only one waiting connection and missed its router in some scans', 'Fixed in firmware 1.3.1 and 1.3.2'],
        ['Updates broke off on weak Wi-Fi', 'The time limit of 5 s was too short for large blocks', '20 s during an update, and three tries'],
        ['A batch stayed in Fault after B came back', 'A went to Fault as well, and it cannot continue from there', 'The gateway pauses A, keeps the batch and continues it']], 'The most important problems', w=[27, 38, 35])
    H('openpoints', 'Known limits')
    H('', '', ul=['The sensor failure is simulated, because the project has no sensor. We measured the time asleep, but not the current.',
        'We turned the hotspot off during a batch before batches could continue by themselves. Since then we have tested a sensor failure and a restart of B, but not this case again.',
        'We saw a Wi-Fi drop send B to sleep only once, by chance. It slept 10 s and came back. We have not yet caused one on purpose during a batch.',
        'Station A has no Wi-Fi link in our design, so its firmware is installed over USB.',
        'The dashboard and the local MQTT commands need a login but are not encrypted. They run between PCs on the local network.',
        'The key is stored in the memory of B without encryption. Someone who holds the board could read it. Firmware files are not signed.',
        'After a full queue, a fault of A or a restart of the gateway, a batch cannot continue and has to be started again.'])

    S('setup', 'Setup and use')
    P('All commands run in PowerShell in the project folder. Replace COM_A, COM_B and B_IP with your own values.')
    H('install', 'First installation')
    H('', '', pre='''python -m venv .venv
.\\.venv\\Scripts\\python.exe -m pip install -r requirements-dev.txt -r requirements-build.txt
python -m venv .tools/mqtt-venv
.\\.tools\\mqtt-venv\\Scripts\\python.exe -m pip install -r requirements-mqtt.txt
./scripts/build.ps1 -Station Production_ESP -Upload -Port COM_A
./scripts/build.ps1 -Station Inspection_ESP -Upload -Port COM_B
.\\.venv\\Scripts\\python.exe scripts/setup_login.py
.\\.venv\\Scripts\\python.exe scripts/setup_cloud_broker.py
.\\.venv\\Scripts\\python.exe scripts/setup_relay.py --port COM_B''')
    P('''<code>setup_login.py</code> creates the dashboard account. The last two commands save the login of the internet broker and give B its secret key. Identify each board by its MAC address before installing, because the COM numbers can change.''')
    H('runit', 'Run a batch')
    H('', '', ol=['Run <code>scripts/start_project.ps1</code>. It opens the Wi-Fi window for B and starts the broker and the gateway. B needs a 2.4 GHz network.',
        'Open <code>http://127.0.0.1:8000</code> and sign in.', 'Open Settings, then Stations. Enter the USB port of A and the address of B, or choose the internet link, and connect.',
        'Under Batch, enter the number of parts, both times, N, K and the room in the queue.', 'Press Start batch. For a benchmark, switch to Benchmarking and choose a protocol.'])
    H('repeat', 'Repeat the tests')
    H('', '', pre='''.\\.venv\\Scripts\\python.exe -m pytest -q
.\\.venv\\Scripts\\python.exe scripts/validate_milestone1.py --serial COM_A --inspector B_IP
.\\.tools\\mqtt-venv\\Scripts\\python.exe scripts/benchmark_comparison.py --host B_IP --output comparison
.\\.venv\\Scripts\\python.exe scripts/benchmark_serial.py --help
.\\.venv\\Scripts\\python.exe scripts/check_modbus_map.py --host B_IP
.\\.venv\\Scripts\\python.exe scripts/validate_encryption.py --help''')
    P('The other checks are in the <code>scripts</code> folder and start with <code>validate_</code>. Their options are explained in the <code>docs</code> folder.')

    S('evidence', 'Where the evidence is')
    P('The folders are inside <code>logs/milestone2</code> if nothing else is written. Most of them have a README with the details. In Wireshark, the filter <code>frame.comment</code> shows our labelled packets. For MQTT, choose Decode As, TCP port 18883, MQTT.')
    T('evid', ['Subject', 'Folder', 'Content'], [
        ['Comparison of five protocols', 'comparison-20261223', 'Raw CSV of every message, results of each run, labelled capture'],
        ['USB serial', 'usb-serial-20261223', 'Raw CSV and labelled serial log'],
        ['Earlier series', 'tcp-20261211, udp-…, mqtt-…, modbus-replacement-…', 'Full matrices from separate days, kept for comparison'],
        ['Mode switch', 'mode-switch-20261224', '15 checks, capture'], ['MQTT commands', 'mqtt-operator-20261224', '17 checks, broker log, capture'],
        ['Modbus map', 'modbus-map-20261224', '13 checks, capture'], ['Encryption', 'encrypted-tcp-20261224', '9 checks, capture with the attacks'],
        ['Two networks', 'relay-…, two-networks-…, two-networks-continue-20261224', 'Batches, hotspot test, captures'],
        ['Wireless update', 'wireless-update-20261224', '28 checks, messages of B, captures'],
        ['Sleep and continuing', 'sleep-mode-20261224, batch-continue-20261224', 'Checks, messages of B, captures'],
        ['Dashboard', 'dashboard-20261224', 'Events and capture of real batches'],
        ['Milestone 1', 'logs/milestone1-20261118', 'Six cases, serial logs of A and B, capture']], 'Evidence folders', w=[25, 42, 33])
    T('docs', ['File in docs', 'Content'], [
        ['production-serial-protocol.md, inspection-protocol.md', 'Every byte of the messages'], ['mqtt-operator.md, modbus-registers.md', 'Topics, accounts, registers'],
        ['encryption.md, two-networks.md, wireless-updates.md, sleep-mode.md', 'The bonus features'], ['operating-modes.md, dashboard.md, BENCHMARK_EVIDENCE.md', 'Modes, page and benchmark results']], 'More details', w=[60, 40])
    P('''<b>Source code:</b> github.com/sara-eng963/MCT431_NetworksProject. <b>Music on the dashboard:</b> "Local Forecast - Elevator" by Kevin MacLeod (incompetech.com), licensed under Creative Commons: By Attribution.''')

    S('appendix', 'Appendix: all benchmark combinations')
    P('Each row combines three runs. Times in ms, goodput in bytes/s, recovery in s. Median, 95%, standard deviation and jitter are the median of the three runs. "On time" leaves out the record that we damaged on purpose. Goodput can be slightly above payload times speed, because the time window can end before the last full interval.')
    for t in NAMES:
        T('app-' + t, ['Payload', 'Speed', 'Type', 'Speed reached', 'Mean', 'Median', '95%', 'Std. dev.', 'Jitter', 'Goodput', 'On time', 'Late', 'Lost', 'Repeats', 'Recovery'], APP[t], NAMES[t] + (' (ESP32 A, cable)' if t == 'usb' else ' (ESP32 B, Wi-Fi)'), cls='num small')
