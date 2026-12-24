"""Local setup window for B; never writes Wi-Fi credentials to PC files or logs."""
import argparse
import json
import queue
import threading
import time
import sys
import tkinter as tk
from pathlib import Path
from tkinter import ttk
import serial
from serial.tools import list_ports

ROOT=Path(__file__).resolve().parents[1]

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port',help='USB port of inspection board B; otherwise select in the window')
    args=parser.parse_args()
    window=tk.Tk()
    window.title('MCT431 — Inspection station B Wi-Fi setup')
    window.resizable(False,False)
    frame=ttk.Frame(window,padding=22);frame.grid()
    ttk.Label(frame,text='Inspection station B Wi-Fi setup',font=('Segoe UI',12,'bold')).grid(row=0,column=0,columnspan=2,sticky='w',pady=(0,12))
    ttk.Label(frame,text='Enter your 2.4 GHz router or phone hotspot network.\nConnect both laptops to this same network.').grid(row=1,column=0,columnspan=2,sticky='w',pady=(0,12))
    ttk.Label(frame,text='Wi-Fi name (SSID)').grid(row=2,column=0,sticky='w',padx=(0,12),pady=6)
    ssid=ttk.Entry(frame,width=34);ssid.grid(row=2,column=1)
    ttk.Label(frame,text='Password').grid(row=3,column=0,sticky='w',pady=6)
    password=ttk.Entry(frame,width=34,show='*');password.grid(row=3,column=1)
    ttk.Label(frame,text='B USB port').grid(row=4,column=0,sticky='w',pady=6)
    ports=[item.device for item in list_ports.comports() if item.vid is not None]
    selected_port=tk.StringVar(value=args.port or '')
    port_box=ttk.Combobox(frame,textvariable=selected_port,values=ports,width=31,state='readonly')
    port_box.grid(row=4,column=1)
    ttk.Label(frame,text='Select the inspection board B, not production A.').grid(row=5,column=0,columnspan=2,sticky='w')
    status=tk.StringVar(value='This replaces B\'s saved network. Stop any batch first.\nCredentials are sent by USB and saved only on B.')
    ttk.Label(frame,textvariable=status,wraplength=440).grid(row=7,column=0,columnspan=2,sticky='w',pady=(12,0))
    events=queue.Queue();running=False;setup_succeeded=False

    def provision(network,secret,port):
        try:
            packet=json.dumps({'ssid':network,'password':secret},ensure_ascii=False).encode()+b'\n'
            uart=serial.Serial(port=None,baudrate=115200,timeout=.2,write_timeout=2)
            uart.dtr=False;uart.rts=False;uart.port=port;uart.open()
            with uart:
                uart.reset_input_buffer()
                uart.rts=True;time.sleep(.1);uart.rts=False
                started=time.monotonic();sent=False;reason=None
                while time.monotonic()-started<60:
                    # B asks for its network within a second after a restart. Board A never does.
                    if not sent and time.monotonic()-started>8:
                        raise TimeoutError(f'The board on {port} is not B, or it did not restart. Choose the other USB port. If the port is right, press EN/RESET on B during the next attempt.')
                    try:message=json.loads(uart.readline())
                    except (ValueError,UnicodeDecodeError):continue
                    if message.get('setup_required') and not sent:
                        uart.write(packet);sent=True
                        events.put(('status','Credentials sent. Waiting for an IP address…'))
                    elif message.get('ip'):
                        if not sent:
                            raise RuntimeError('B reused its old network without accepting setup. Upload the updated inspection firmware first.')
                        # Only the address and port are saved; never credentials.
                        destination=ROOT/'.tools/inspection-network.json'
                        destination.parent.mkdir(parents=True,exist_ok=True)
                        try:settings=json.loads(destination.read_text(encoding='utf-8'))
                        except (FileNotFoundError,ValueError):settings={}
                        settings.update(host=message['ip'],port=message['port'])
                        destination.write_text(json.dumps(settings)+'\n',encoding='utf-8')
                        events.put(('success',f'Connected! B is {message["ip"]}:{message["port"]}. You can close this window.'))
                        return
                    elif message.get('event')=='wifi_lost' and sent:reason=message.get('reason')
                    elif message.get('error'):raise RuntimeError(message['error'])
                if reason==201:raise TimeoutError(f'B cannot find a network named "{network}". Check the name, turn the hotspot on and use 2.4 GHz.')
                if reason in (2,15,202,204):raise TimeoutError('B found the network but could not sign in. Check the password.')
                raise TimeoutError('B did not get an address. Check hotspot name, password and 2.4 GHz mode, then try again.')
        except Exception as exc:events.put(('error',str(exc)))

    def connect():
        nonlocal running
        network,secret=ssid.get(),password.get()
        if not selected_port.get():
            status.set('Select inspection B USB port first.');return
        if not 1<=len(network.encode())<=31 or len(secret.encode())>63:
            status.set('Use an SSID of 1–31 bytes and password of at most 63 bytes.');return
        running=True;button.config(state='disabled');ssid.config(state='disabled')
        password.delete(0,'end');password.config(state='disabled')
        port_box.config(state='disabled')
        status.set('Resetting B and connecting…')
        threading.Thread(target=provision,args=(network,secret,selected_port.get()),daemon=True).start()

    def poll():
        nonlocal running,setup_succeeded
        while True:
            try:kind,text=events.get_nowait()
            except queue.Empty:break
            status.set(text)
            if kind in ('success','error'):
                running=False
                if kind=='error':
                    button.config(state='normal');ssid.config(state='normal');password.config(state='normal')
                    port_box.config(state='readonly')
                else:setup_succeeded=True
        window.after(100,poll)

    button=ttk.Button(frame,text='Save network and connect B',command=connect)
    button.grid(row=6,column=0,columnspan=2,pady=(15,0))
    def close():
        if running:status.set('Please wait for the connection attempt to finish before closing.')
        else:window.destroy()
    window.protocol('WM_DELETE_WINDOW',close)
    ssid.focus_set();poll();window.mainloop()
    return 0 if setup_succeeded else 2

if __name__=='__main__':sys.exit(main())
