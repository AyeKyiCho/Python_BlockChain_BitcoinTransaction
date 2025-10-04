#!/usr/bin/env python
# coding: utf-8

# In[1]:


import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import requests
import pandas as pd
import numpy as np
import os
import time  # handle rate limiting

# -----------------------------
# Global variables
# -----------------------------
input_stats_all = []
output_stats_all = []

# -----------------------------
# API Config
# -----------------------------
BLOCKCHAIN = "blockchain"  # options: "blockchain" or "blockcypher"
BLOCKCYPHER_TOKEN = "b515e5a41d0f41eea6a3b76c873b6f09"  

# -----------------------------
# Fetch transactions with retry/backoff
# -----------------------------
def fetch_transactions(address):
    input_rows = []
    output_rows = []
    limit = 50
    offset = 0
    retries = 5

    while True:
        try:
            if BLOCKCHAIN == "blockchain":
                url = f"https://blockchain.info/rawaddr/{address}?limit={limit}&offset={offset}"
            else:  # BlockCypher
                url = f"https://api.blockcypher.com/v1/btc/main/addrs/{address}/full?limit={limit}&token={b515e5a41d0f41eea6a3b76c873b6f09}"
            response = requests.get(url, timeout=15)
            if response.status_code == 429:  # rate limited
                time.sleep(5)
                continue
            response.raise_for_status()
            data = response.json()
            total_txs = data.get("n_tx", len(data.get("txs", [])))
            break
        except Exception as e:
            retries -= 1
            if retries <= 0:
                raise Exception(f"Failed fetching {address}: {e}")
            time.sleep(2)

    # Fetch all transactions in pages
    while offset < total_txs:
        try:
            if BLOCKCHAIN == "blockchain":
                url = f"https://blockchain.info/rawaddr/{address}?limit={limit}&offset={offset}"
            else:
                url = f"https://api.blockcypher.com/v1/btc/main/addrs/{address}/full?limit={limit}&token={b515e5a41d0f41eea6a3b76c873b6f09}"
            response = requests.get(url, timeout=15)
            if response.status_code == 429:
                time.sleep(5)
                continue
            response.raise_for_status()
            data = response.json()
            txs = data.get("txs", [])
        except Exception as e:
            raise Exception(f"Error fetching page for {address}: {e}")

        for tx in txs:
            inputs = [inp['prev_out']['addr'] for inp in tx['inputs'] if 'prev_out' in inp and 'addr' in inp['prev_out']]
            outputs = [out['addr'] for out in tx['out'] if 'addr' in out]
            input_values = [inp['prev_out'].get('value',0)/1e8 for inp in tx['inputs'] if 'prev_out' in inp]
            output_values = [out.get('value',0)/1e8 for out in tx['out']]

            if address in inputs:
                input_rows.append({
                    'tx_hash': tx['hash'],
                    'senders': inputs,
                    'num_senders': len(inputs),
                    'receivers': outputs,
                    'num_receivers': len(outputs),
                    'total_input': sum(input_values),
                    'total_output': sum(output_values),
                    'avg_output_per_receiver': sum(output_values)/len(outputs) if outputs else 0
                })

            if address in outputs:
                output_rows.append({
                    'tx_hash': tx['hash'],
                    'senders': inputs,
                    'num_senders': len(inputs),
                    'receivers': outputs,
                    'num_receivers': len(outputs),
                    'total_input': sum(input_values),
                    'total_output': sum(output_values),
                    'avg_input_per_sender': sum(input_values)/len(inputs) if inputs else 0
                })

        offset += limit
        time.sleep(1)  # rate-limit control

    return input_rows, output_rows

# -----------------------------
# Input stats calculation
# -----------------------------
def calculate_input_stats(input_rows, address):
    if not input_rows:
        return None
    total_tx = len(input_rows)
    all_receivers = [r for tx in input_rows for r in tx['receivers'] if r != address]
    unique_receivers = set(all_receivers)
    recipients_per_tx = [len([r for r in tx['receivers'] if r != address]) for tx in input_rows]
    senders_per_tx = [tx['num_senders'] for tx in input_rows]
    coins_transferred = [sum([tx['total_output']/tx['num_receivers'] for i, r in enumerate(tx['receivers']) if r != address]) for tx in input_rows]
    avg_coins_per_receiver = [sum([tx['total_output']/tx['num_receivers'] for i, r in enumerate(tx['receivers']) if r != address])/len([r for r in tx['receivers'] if r != address]) if len([r for r in tx['receivers'] if r != address])>0 else 0 for tx in input_rows]

    stats = {
        'Address': address,
        'No. of in. transactions': total_tx,
        'Total recipient addresses (excluding self as change)': len(all_receivers),
        'Number of unique recipient addresses': len(unique_receivers),
        'Average number of recipients per transaction': np.mean(recipients_per_tx),
        'Max number of recipients in a transaction': np.max(recipients_per_tx),
        'Min number of recipients in a transaction': np.min(recipients_per_tx),
        'Standard deviation of recipients counts': np.std(recipients_per_tx),
        'Total sender addresses in in. transactions': sum(senders_per_tx),
        'Number of unique senders’ addresses': len(set([s for tx in input_rows for s in tx['senders']])),
        'Average number of senders per transaction': np.mean(senders_per_tx),
        'Max number of senders in a transaction': np.max(senders_per_tx),
        'Min number of senders in a transaction': np.min(senders_per_tx),
        'Standard deviation of sender counts': np.std(senders_per_tx),
        'Total coins transferred (excluding change)': sum(coins_transferred),
        'Average coins transferred per transaction': np.mean(coins_transferred),
        'Min coins transferred in one transaction': np.min(coins_transferred),
        'Max coins transferred in one transaction': np.max(coins_transferred),
        'Standard deviation of coins transferred': np.std(coins_transferred),
        'Avg. coins transferred per receiver': np.mean(avg_coins_per_receiver),
        'Avg. coins transferred per unique receiver': np.mean([sum([tx['total_output']/tx['num_receivers'] for i, r in enumerate(tx['receivers']) if r != address])/len(unique_receivers) if len(unique_receivers)>0 else 0 for tx in input_rows])
    }
    return stats

# -----------------------------
# Output stats calculation
# -----------------------------
def calculate_output_stats(output_rows, address):
    if not output_rows:
        return None
    total_tx = len(output_rows)
    all_senders = [s for tx in output_rows for s in tx['senders'] if s != address]
    unique_senders = set(all_senders)
    senders_per_tx = [len([s for s in tx['senders'] if s != address]) for tx in output_rows]
    receivers_per_tx = [tx['num_receivers'] for tx in output_rows]
    all_receivers = [r for tx in output_rows for r in tx['receivers']]
    unique_receivers = set(all_receivers)

    coins_received = []
    for tx in output_rows:
        total = 0
        for i, r in enumerate(tx['receivers']):
            if r != address:
                total += tx['total_output']/tx['num_receivers']
        coins_received.append(total)
    
    avg_coins_per_sender = [tx['avg_input_per_sender'] for tx in output_rows]

    stats = {
        'Address': address,
        'Number of out. transactions': total_tx,
        'Total senders’ addresses (excluding self as change)': len(all_senders),
        'Number of unique sender addresses': len(unique_senders),
        'Average number of senders per transaction': np.mean(senders_per_tx),
        'Max number of senders in a transaction': np.max(senders_per_tx),
        'Min number of senders in a transaction': np.min(senders_per_tx),
        'Variation (std. dev.) in senders count': np.std(senders_per_tx),
        'Total receivers addresses in out. transactions': sum(receivers_per_tx),
        'Number of unique receivers addresses': len(unique_receivers),
        'Average number of receivers per transaction': np.mean(receivers_per_tx),
        'Max number of receivers in a transaction': np.max(receivers_per_tx),
        'Min number of receivers in a transaction': np.min(receivers_per_tx),
        'Variation in receivers count': np.std(receivers_per_tx),
        'Total coins received (excluding change)': sum(coins_received),
        'Average coins received per transaction': np.mean(coins_received),
        'Min coins received in one transaction': np.min(coins_received),
        'Max coins received in one transaction': np.max(coins_received),
        'Variation (i.e., S.D) in coins received': np.std(coins_received),
        'Avg. coins per sender': np.mean(avg_coins_per_sender)
    }
    return stats

# -----------------------------
# Populate Treeview
# -----------------------------
def populate_treeview(tree, stats_all, is_output=False):
    for item in tree.get_children():
        tree.delete(item)
    for row in stats_all:
        idx_counter = 1
        for key, value in row.items():
            if key == "Address":
                tree.insert("", "end", values=("", key, value), tags=("address",))
            else:
                if is_output and key in [
                    "Total senders’ addresses (excluding self as change)",
                    "Variation (std. dev.) in senders count",
                    "Total coins received (excluding change)",
                    "Variation (i.e., S.D) in coins received"
                ]:
                    tag = "highlight"
                elif not is_output and key in [
                    "Total recipient addresses (excluding self as change)",
                    "Total coins transferred (excluding change)"
                ]:
                    tag = "highlight_input"
                else:
                    tag = "even" if idx_counter % 2 == 0 else "odd"
                tree.insert("", "end", values=(idx_counter, key, value), tags=(tag,))
                idx_counter += 1

# -----------------------------
# Save stats to Excel
# -----------------------------
def save_stats_to_excel():
    global input_stats_all, output_stats_all
    if not input_stats_all and not output_stats_all:
        messagebox.showwarning("Warning", "No data to save!")
        return

    downloads_path = os.path.join(os.path.expanduser("~"), "Downloads")
    excel_file = os.path.join(downloads_path, "Bitcoin_Transaction_Stats.xlsx")

    try:
        if os.path.exists(excel_file):
            existing_input = pd.read_excel(excel_file, sheet_name="Input Stats")
            existing_output = pd.read_excel(excel_file, sheet_name="Output Stats")
            input_df = pd.concat([existing_input, pd.DataFrame(input_stats_all)], ignore_index=True)
            output_df = pd.concat([existing_output, pd.DataFrame(output_stats_all)], ignore_index=True)
        else:
            input_df = pd.DataFrame(input_stats_all)
            output_df = pd.DataFrame(output_stats_all)

        with pd.ExcelWriter(excel_file, engine='openpyxl') as writer:
            input_df.to_excel(writer, index=False, sheet_name="Input Stats")
            output_df.to_excel(writer, index=False, sheet_name="Output Stats")
        messagebox.showinfo("Success", f"Excel file saved at: {excel_file}")

    except PermissionError:
        messagebox.showwarning("Permission Denied", "Excel file is open. Choose a new location to save.")
        save_file = filedialog.asksaveasfilename(defaultextension=".xlsx",
                                                 filetypes=[("Excel files","*.xlsx")],
                                                 title="Choose location to save Excel file")
        if save_file:
            with pd.ExcelWriter(save_file, engine='openpyxl') as writer:
                pd.DataFrame(input_stats_all).to_excel(writer, index=False, sheet_name="Input Stats")
                pd.DataFrame(output_stats_all).to_excel(writer, index=False, sheet_name="Output Stats")
            messagebox.showinfo("Success", f"Excel file saved at: {save_file}")

# -----------------------------
# Fetch & display
# -----------------------------
def fetch_and_display():
    global input_stats_all, output_stats_all
    addresses = address_entry.get()
    input_stats_all.clear()
    output_stats_all.clear()
    addresses_list = [addr.strip() for addr in addresses.split(",")][:10]

    progress_bar['maximum'] = len(addresses_list)
    for i, addr in enumerate(addresses_list, 1):
        if addr:
            try:
                input_rows, output_rows = fetch_transactions(addr)
                input_stats = calculate_input_stats(input_rows, addr)
                output_stats = calculate_output_stats(output_rows, addr)
                if input_stats:
                    input_stats_all.append(input_stats)
                if output_stats:
                    output_stats_all.append(output_stats)
            except Exception as e:
                messagebox.showerror("Error", str(e))
        progress_bar['value'] = i
        root.update_idletasks()
        time.sleep(2)  # extra pause between addresses

    populate_treeview(input_tree, input_stats_all, is_output=False)
    populate_treeview(output_tree, output_stats_all, is_output=True)
    messagebox.showinfo("Done", "Stats fetched and displayed!")

# -----------------------------
# GUI
# -----------------------------
root = tk.Tk()
root.title("Comp-5413-AB Assignment #02")
root.geometry("1000x700")

style = ttk.Style()
style.configure("Treeview", rowheight=25)

# Title Label
title_label = tk.Label(root, text="Extracting and Analyzing Bitcoin Transaction Data Using Blockchain APIs",
                       font=("Arial", 14, "bold"), bg="#d1e7dd", fg="#0f5132", relief="solid", bd=2)
title_label.pack(fill="x", pady=5, padx=5)

# Address input
tk.Label(root, text="Enter up to 10 Bitcoin addresses (comma-separated):").pack(pady=5)
address_entry = tk.Entry(root, width=100)
address_entry.insert(0, "1L1uoEGx7TRGRwkBDyvLM7xDNLdFS5Pdyu")
address_entry.pack(pady=5)

# Buttons and progress bar
button_frame = tk.Frame(root)
button_frame.pack(pady=10)
tk.Button(button_frame, text="Fetch & Display Stats", command=fetch_and_display, bg="#0d6efd", fg="white").pack(side="left", padx=5)
tk.Button(button_frame, text="Save Results as Excel", command=save_stats_to_excel, bg="#198754", fg="white").pack(side="left", padx=5)
progress_bar = ttk.Progressbar(root, orient='horizontal', length=400, mode='determinate')
progress_bar.pack(pady=5)

# Tabs
notebook = ttk.Notebook(root)
notebook.pack(fill='both', expand=True, padx=5, pady=5)

# Input Tab
input_tab = ttk.Frame(notebook)
notebook.add(input_tab, text="Input Transactions")
input_tree = ttk.Treeview(input_tab, columns=("No", "Parameter", "Value"), show='headings')
input_tree.heading("No", text="#")
input_tree.heading("Parameter", text="Parameter")
input_tree.heading("Value", text="Value")
input_tree.column("No", width=50, anchor='center')
input_tree.column("Parameter", width=500, anchor='w')
input_tree.column("Value", width=200, anchor='center')
input_tree.pack(side='left', fill='both', expand=True)
scroll_y_input = ttk.Scrollbar(input_tab, orient='vertical', command=input_tree.yview)
scroll_y_input.pack(side='right', fill='y')
input_tree.configure(yscrollcommand=scroll_y_input.set)

# Output Tab
output_tab = ttk.Frame(notebook)
notebook.add(output_tab, text="Output Transactions")
output_tree = ttk.Treeview(output_tab, columns=("No", "Parameter", "Value"), show='headings')
output_tree.heading("No", text="#")
output_tree.heading("Parameter", text="Parameter")
output_tree.heading("Value", text="Value")
output_tree.column("No", width=50, anchor='center')
output_tree.column("Parameter", width=500, anchor='w')
output_tree.column("Value", width=200, anchor='center')
output_tree.pack(side='left', fill='both', expand=True)
scroll_y_output = ttk.Scrollbar(output_tab, orient='vertical', command=output_tree.yview)
scroll_y_output.pack(side='right', fill='y')
output_tree.configure(yscrollcommand=scroll_y_output.set)

# Color tags
for tree in [input_tree, output_tree]:
    tree.tag_configure('address', background='#ffeb99', font=('TkDefaultFont', 10, 'bold'))
    tree.tag_configure('even', background='#f0f0f0')
    tree.tag_configure('odd', background='#ffffff')
output_tree.tag_configure('highlight', background='#ffd699', font=('TkDefaultFont', 10, 'bold'))  # orange
input_tree.tag_configure('highlight_input', background='#c0e0ff', font=('TkDefaultFont', 10, 'bold'))  # light blue

# Author label
author_label = tk.Label(
    root,
    text="Std Name: Aye Kyi Kyi Cho, Std ID: 1276026",
    font=("Arial", 10, "bold italic"),
    fg="#1a73e8"
)
author_label.pack(side="bottom", pady=5)

root.mainloop()

