#!/usr/bin/env python3
"""
Channels Lineup
---------------
Group and order your Channels DVR channels (News, Sports, Movies, ...) and keep
channel collections such as "All Channels" in that order, including new channels
that show up later.

Usage:
    python3 channels_lineup.py [DVR_ADDRESS] [--port 8189]

    DVR_ADDRESS  e.g. 192.168.1.50:8089 or http://dvr.local:8089. Optional: without it (or
                 CHANNELS_DVR), the page asks for the address the first time you open it.

Then open http://localhost:8189. Only the Python 3 standard library is needed.
See README.md for Docker, settings and how the scheduled update works.
"""
import argparse
import hashlib
import json
import os
import re
import socket
import sys
import threading
import time
import urllib.error
import xml.etree.ElementTree as ET
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
def env(name):
    """A setting from the environment. Earlier versions used LINEUP_ / SORTER_ prefixes; those still work."""
    for n in (name, "LINEUP_" + name, "SORTER_" + name):
        if os.environ.get(n):
            return os.environ[n]
    return None


# Where your groups and settings are kept (DATA_DIR; /data, a volume, in Docker)
DATA_DIR = env("DATA_DIR") or HERE
os.makedirs(DATA_DIR, exist_ok=True)
LAYOUT_FILE = os.path.join(DATA_DIR, "channels_layout.json")
PROXY_PREFIXES = ("/devices", "/dvr/collections/channels")

APP_VERSION = "0.1.0"  # also the release tag (v0.1.0); CI checks they match
PAGE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Channels Lineup</title>
<link rel="icon" type="image/svg+xml" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'%3E%3Crect width='64' height='64' rx='14' fill='%23171a21'/%3E%3Crect x='10' y='12' width='8' height='8' rx='2' fill='%235b8cff'/%3E%3Crect x='22' y='12' width='32' height='8' rx='3' fill='%235b8cff'/%3E%3Crect x='10' y='28' width='8' height='8' rx='2' fill='%233ecf8e'/%3E%3Crect x='22' y='28' width='24' height='8' rx='3' fill='%233ecf8e'/%3E%3Crect x='10' y='44' width='8' height='8' rx='2' fill='%23f5a524'/%3E%3Crect x='22' y='44' width='28' height='8' rx='3' fill='%23f5a524'/%3E%3C/svg%3E">
<style>
:root{
  --bg:#0f1115; --panel:#171a21; --panel2:#1e222b; --line:#2a2f3a; --text:#e6e8ee; --dim:#8b93a5;
  --accent:#4f8cff; --accent2:#2d5fc4; --ok:#3ecf8e; --warn:#f5a524; --bad:#ef5b5b; --sel:#24324d;
  --radius:10px; --font: ui-sans-serif, system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
}
*{box-sizing:border-box}
html,body{margin:0;height:100%;background:var(--bg);color:var(--text);font:14px/1.35 var(--font)}
button,select,input{font:inherit;color:inherit}
button{background:var(--panel2);border:1px solid var(--line);border-radius:8px;padding:6px 11px;cursor:pointer}
button:hover{border-color:#3b4252}
button.primary{background:var(--accent);border-color:var(--accent);color:#fff;font-weight:600}
button.primary:hover{background:var(--accent2)}
button.primary:disabled{opacity:.45;cursor:default}
button.ghost{background:transparent;border-color:transparent;color:var(--dim);padding:4px 6px}
button.ghost:hover{color:var(--text);background:var(--panel2)}
select,input[type=text],input[type=search]{background:var(--panel2);border:1px solid var(--line);border-radius:8px;padding:6px 9px}
input:focus,select:focus{outline:2px solid var(--accent);outline-offset:-1px}
.app{display:grid;grid-template-rows:auto auto 1fr;height:100vh}
header{display:flex;align-items:center;gap:12px;padding:10px 16px;border-bottom:1px solid var(--line);background:var(--panel)}
header h1{font-size:16px;margin:0 8px 0 0;font-weight:650;white-space:nowrap}
.status{font-size:12px;color:var(--dim);display:flex;align-items:center;gap:6px;white-space:nowrap}
.dot{width:8px;height:8px;border-radius:50%;background:var(--dim)}
.dot.ok{background:var(--ok)} .dot.bad{background:var(--bad)}
.spacer{flex:1}
.toolbar{display:flex;flex-wrap:wrap;align-items:center;gap:8px 18px;padding:8px 16px;border-bottom:1px solid var(--line)}
.tgroup{display:flex;flex-wrap:wrap;align-items:center;gap:8px}
.tgroup.filters{padding:3px 8px 3px 6px;border:1px solid var(--line);border-radius:10px;background:#14161c}
.ftitle{font-size:11px;text-transform:uppercase;letter-spacing:.06em}
#statusPick.filtering{border-color:var(--warn);background:#33280f}
#statusPick .cnt{color:var(--warn);font-weight:600}
.filterbar{display:flex;align-items:center;gap:14px;padding:6px 16px;font-size:13px;background:#1a1d26;border-bottom:1px solid var(--line)}
#rvActions{display:inline-flex}
.datapanel{position:fixed;top:52px;left:12px;z-index:35;width:min(440px,92vw);background:var(--panel2);border:1px solid var(--line);border-radius:12px;padding:12px 14px;box-shadow:0 10px 30px rgba(0,0,0,.5);display:none;font-size:13px}
.datapanel.show{display:block}
.datapanel h4{margin:0 0 8px;font-size:12px;text-transform:uppercase;letter-spacing:.06em;color:var(--dim)}
.dp-row{padding:6px 0;border-bottom:1px solid var(--line)}
#notes .note{display:block;padding:6px 0;border-bottom:1px solid var(--line)}
#notes .warn{color:var(--warn)} #notes .bad{color:var(--bad)}
#banner{display:flex;align-items:center;gap:10px;margin:8px 14px 0;padding:8px 12px;border:1px solid var(--warn);border-radius:8px;background:var(--panel);color:var(--text)}
#banner .msg{flex:1}
#busy{position:fixed;top:64px;left:50%;transform:translateX(-50%);z-index:60;display:flex;align-items:center;gap:8px;padding:7px 14px;border-radius:999px;background:var(--panel2);border:1px solid var(--accent);box-shadow:0 4px 18px #0008;font-size:13px}
#busy .spin{width:12px;height:12px;border-radius:50%;border:2px solid var(--accent);border-top-color:transparent;animation:spin .8s linear infinite}
@keyframes spin{to{transform:rotate(360deg)}}
#dataBtn{display:flex;align-items:center;gap:6px;padding:4px 8px}
.warnbadge{background:var(--warn);color:#0f1115;font-weight:800;border-radius:999px;width:16px;height:16px;display:inline-flex;align-items:center;justify-content:center;font-size:11px}
#settingsBtn{font-size:26px;line-height:1;padding:1px 9px 3px;min-height:34px}
.statusline{display:flex;align-items:center;gap:14px;padding:4px 16px;font-size:12px;color:var(--dim);border-bottom:1px solid var(--line);background:#13151b;min-height:26px}
.statusline .warn{color:var(--warn)} .statusline .bad{color:var(--bad)}
.statusline .note{cursor:default}
.statusline > *{white-space:nowrap}
#notes{overflow:hidden;text-overflow:ellipsis;min-width:0;flex:1}
#guideStatus{flex:none}
#jumpSel{width:150px}
.col-sub button.primary{font-size:13px;padding:6px 8px}
button.link{background:none;border:0;color:var(--dim);padding:2px 4px;text-decoration:underline dotted;font-size:12px}
button.link:hover{color:var(--text)}
.app{grid-template-rows:auto auto auto 1fr;grid-template-columns:minmax(0,1fr)}
.statusline{overflow:hidden}
header{min-width:0}
.setrow{display:flex;gap:10px;align-items:flex-start;padding:10px 0;border-bottom:1px solid var(--line);cursor:pointer}
.setrow input{margin-top:3px}
.k{color:var(--dim);font-size:12px}
a{color:#8fb4ff} a:hover{color:#b9d0ff}
#settings h4{margin:18px 0 8px;font-size:12px;text-transform:uppercase;letter-spacing:.06em;color:var(--dim)}
.setbtns{display:flex;gap:8px;flex-wrap:wrap}
button.danger{color:var(--bad);border-color:#5a2a2a}
.col.addcol{flex:0 0 170px;border-style:dashed;background:transparent;align-items:center;justify-content:center;cursor:pointer;color:var(--dim)}
.col.addcol:hover{color:var(--text);border-color:var(--accent)}
.inbox{display:flex;flex-direction:column;gap:6px;padding:8px 10px;border-bottom:1px solid var(--line)}
.inbox button{width:100%}
.ch .srcdot{width:9px;height:9px;border-radius:50%;flex:none}
.chip .srcdot{display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:5px;vertical-align:0}
.ch .badge{font-size:11px;padding:1px 4px;border-radius:4px;border:1px solid currentColor;line-height:1.2}
.ch .new{font-size:10px;padding:1px 5px}
.board.compact .col{flex-basis:215px}
.board.compact .ch{padding:3px 5px;gap:6px;font-size:13px}
.board.compact .ch .logo{width:34px;height:21px}
.board.compact .ch .num{width:38px}
.toast{top:auto !important;bottom:18px;left:18px !important;transform:none !important}
.toolbar label{display:flex;align-items:center;gap:6px;color:var(--dim);font-size:13px}
.chips{display:flex;gap:6px;flex-wrap:wrap}
/* Rules… editor */
.rule{border:1px solid var(--line);border-radius:10px;padding:10px 12px;margin:10px 0;background:var(--panel)}
.rule .rhead{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-bottom:8px}
.rule .rhead b{font-size:13px} .rule .rhead .sp{flex:1}
.rule .tag{font-size:11px;color:var(--dim);border:1px solid var(--line);border-radius:999px;padding:1px 7px}
.rule .tag.ed{color:var(--warn);border-color:rgba(245,165,36,.5)}
.rule .del{background:none;border:0;color:var(--dim);cursor:pointer;font-size:15px;padding:0 4px} .rule .del:hover{color:var(--bad,#ef5b5b)}
.terms{display:flex;gap:5px;flex-wrap:wrap;align-items:center}
.term{font-size:12px;padding:2px 4px 2px 9px;border-radius:999px;border:1px solid var(--line);background:var(--panel2);display:inline-flex;align-items:center;gap:2px}
.term.re{font-family:ui-monospace,Menlo,monospace;font-size:11px;color:#b9d0ff}
.term button{background:none;border:0;color:var(--dim);cursor:pointer;padding:0 3px;font-size:13px;line-height:1}
.terms input{width:150px!important;padding:3px 8px!important;font-size:12px}
.cond{display:flex;gap:6px;align-items:center;margin:5px 0;flex-wrap:wrap}
.cond select,.cond input{width:auto!important;font-size:12px;padding:4px 7px!important}
.cond input.num{width:70px!important}
.rule .opt{display:flex;align-items:center;font-size:12px;color:var(--dim);margin-top:8px}
#rPrev{font-size:12px;color:var(--dim);flex:1;align-self:center}
.chip{font-size:12px;padding:3px 9px;border-radius:999px;border:1px solid var(--line);background:var(--panel);cursor:pointer;color:var(--dim)}
.chip.on{color:var(--text);border-color:var(--accent);background:#1b2740}
.dirty{color:var(--warn);font-size:12px}
#updateBtn{white-space:nowrap} #updateBtn.busy{opacity:.7;cursor:progress}
.setcol{display:block;padding:10px 0;border-bottom:1px solid var(--line)} .setcol select{margin-top:8px;width:100%}
.updrow{padding:7px 0;border-bottom:1px solid var(--line);font-size:12px}
.updrow .t{color:var(--dim)} .updrow .sk{color:var(--warn)} .updrow .er{color:var(--bad,#ef5b5b)}
.updrow ul{margin:4px 0 0 16px;padding:0;color:var(--dim)}
.board{display:flex;gap:12px;padding:12px 16px;overflow-x:auto;overflow-y:hidden;align-items:stretch}
.col{flex:0 0 280px;min-width:0;display:flex;flex-direction:column;background:var(--panel);border:1px solid var(--line);border-radius:var(--radius);min-height:0;max-height:100%}
.col.special{background:#14161c}
.col.collapsed{flex-basis:170px}
.col.collapsed .list{display:flex;align-items:center;justify-content:center}
.collapsed-note{color:var(--dim);font-size:12px;text-align:center;padding:16px 8px}
.col.dragover-col{outline:2px dashed var(--accent);outline-offset:-2px}
.col-head{display:flex;align-items:center;gap:6px;padding:8px 8px 8px 10px;border-bottom:1px solid var(--line);cursor:grab;user-select:none}
.col.special .col-head{cursor:default}
.col-head .swatch{width:10px;height:10px;border-radius:3px;flex:none}
.col-head .name{font-weight:600;flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.col-head .name[contenteditable=true]{outline:1px solid var(--accent);border-radius:4px;padding:0 3px;white-space:normal}
.col-head .count{font-size:12px;color:var(--dim);background:var(--panel2);border-radius:999px;padding:1px 8px}
.col-sub{font-size:11px;color:var(--dim);padding:4px 10px;border-bottom:1px solid var(--line)}
.list{flex:1;overflow-y:auto;padding:6px;min-height:60px}
.list.empty::after{content:"Drop channels here";display:block;text-align:center;color:var(--dim);font-size:12px;padding:18px 0}
.ch{display:flex;align-items:center;gap:8px;padding:5px 6px;border-radius:7px;cursor:grab;user-select:none;border:1px solid transparent;position:relative}
.ch:hover{background:var(--panel2)}
.ch.sel{background:var(--sel);border-color:#35507f}
.ch.hidden{opacity:.5}
.ch.dragging{opacity:.35}
.ch .logo{width:48px;height:30px;flex:none;display:flex;align-items:center;justify-content:center;border-radius:4px;overflow:hidden;padding:1px}
/* dark logos: flip brightness but keep hues (dark-mode trick), instead of a light box behind them */
.logo.darklogo img,img.darklogo{filter:invert(1) hue-rotate(180deg) brightness(1.05)}
.ch .logo img{width:100%;height:100%;object-fit:contain}
.ch .logo span{font-size:9px;color:var(--dim)}
.ch .num{font-variant-numeric:tabular-nums;color:var(--dim);font-size:12px;width:44px;flex:none;text-align:right}
.ch .nm{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.ch .src{font-size:10px;color:var(--dim);border:1px solid var(--line);border-radius:4px;padding:0 4px;max-width:70px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;flex:none}
.ch .badge{font-size:10px;color:var(--warn)}
.ch .new{font-size:9px;font-weight:700;color:#0f1115;background:var(--ok);border-radius:4px;padding:0 4px;flex:none}
.chip.off{text-decoration:line-through;opacity:.55}
.srcrow{display:grid;grid-template-columns:1fr auto;align-items:center;column-gap:12px;row-gap:6px;padding:9px 2px;border-bottom:1px solid var(--line);text-align:left}
.srcrow:last-child{border-bottom:0}
.srcrow .who{display:flex;flex-direction:column;align-items:flex-start;min-width:0}
.srcrow .who b{font-weight:600;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:100%}
.srcrow .sub{color:var(--dim);font-size:12px}
.srcrow .dynopts{grid-column:1 / -1;display:flex;flex-wrap:wrap;gap:6px;align-items:center;justify-content:flex-start;font-size:12px;color:var(--dim)}
.srcfilter{margin:4px 0 8px;width:100%}
.chip.newchip{border-color:var(--ok);color:var(--ok)}
.chip.newchip.on{background:#173326;color:#bff3da}
.ch .ord{width:52px;flex:none;padding:3px 6px;font-size:13px;text-align:right;font-variant-numeric:tabular-nums;border-radius:6px;
  background:#0b0d12;color:var(--text);border:1px solid #3a4254;-webkit-text-fill-color:var(--text)}
.ch .ord:focus{border-color:var(--accent);outline:2px solid var(--accent);outline-offset:-1px;background:#0f1626}
.ch .ord.bad{outline:2px solid var(--bad)}
.ch.numbering{cursor:default}
#numMode.on{background:#1b2740;border-color:var(--accent)}
.drop-line{height:2px;background:var(--accent);border-radius:2px;margin:-1px 4px}
#hovercard{position:fixed;z-index:60;pointer-events:none;display:none;max-width:340px;background:#0b0d12;border:1px solid #3a4254;border-radius:10px;padding:9px 11px;font-size:12px;line-height:1.45;box-shadow:0 8px 24px rgba(0,0,0,.5)}
#hovercard b{font-size:13px}
#hovercard .k{color:var(--dim)}
#hovercard .rv{color:var(--warn)}
.pill{display:inline-flex;align-items:center;gap:5px;flex:none;font-size:11px;line-height:1.5;padding:0 8px;border-radius:999px;border:1px solid transparent;white-space:nowrap}
.pill.dup{color:#ffcf7a;background:rgba(245,165,36,.16);border-color:rgba(245,165,36,.45);cursor:pointer}
.pill.dup:hover{background:rgba(245,165,36,.28)}
.pill.dup.ok{color:#9ff0c9;background:rgba(62,207,142,.14);border-color:rgba(62,207,142,.4)}
.pill.miss{color:#ffb3b3;background:rgba(239,91,91,.16);border-color:rgba(239,91,91,.45)}
.pill.miss.ok{color:var(--dim);background:transparent;border-color:var(--line)}
.sw{display:inline-block;width:26px;height:15px;border-radius:999px;background:#3a4050;position:relative;vertical-align:-3px;margin-right:9px;transition:background .15s}
.sw::after{content:"";position:absolute;top:2px;left:2px;width:11px;height:11px;border-radius:50%;background:#c9ced8;transition:left .15s}
.sw.on{background:var(--accent)} .sw.on::after{left:13px;background:#fff}
/* every checkbox is drawn as the same switch as the source filter */
input[type=checkbox]{appearance:none;-webkit-appearance:none;flex:none;width:26px;height:15px;border-radius:999px;background:#3a4050;position:relative;
  vertical-align:-3px;margin:0 9px 0 0;cursor:pointer;transition:background .15s;border:0}
input[type=checkbox]::after{content:"";position:absolute;top:2px;left:2px;width:11px;height:11px;border-radius:50%;background:#c9ced8;transition:left .15s}
input[type=checkbox]:checked{background:var(--accent)} input[type=checkbox]:checked::after{left:13px;background:#fff}
input[type=checkbox]:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
#srcPick.filtering{border-color:var(--accent);background:#1b2740}
.pill.stack{color:#b9d0ff;background:rgba(79,140,255,.14);border-color:rgba(79,140,255,.4)}
.pill.new{color:#0f1115;background:var(--ok);font-weight:700}
.pill.src{color:var(--dim);border-color:var(--line);max-width:110px}
.pill.src i{width:8px;height:8px;border-radius:50%;flex:none;display:inline-block}
.pill.src .srclbl{overflow:hidden;text-overflow:ellipsis}
.board.compact .pill.src{padding:0 3px;border-color:transparent}
.board.compact .pill.src .srclbl{display:none}
.ch .rvdot{width:7px;height:7px;border-radius:50%;background:var(--warn);flex:none}
.chip.rvchip{border-color:var(--warn);color:var(--warn)}
.chip.rvchip.on{background:#33280f;color:#ffe1a8}
.selbar{position:fixed;left:50%;bottom:18px;transform:translateX(-50%);background:var(--panel2);border:1px solid var(--line);border-radius:12px;padding:8px 10px;display:none;align-items:center;gap:8px;box-shadow:0 8px 30px rgba(0,0,0,.45);z-index:20}
.selbar.show{display:flex}
.selbar button{white-space:nowrap}
.menu{position:fixed;background:var(--panel2);border:1px solid var(--line);border-radius:10px;padding:4px;min-width:190px;box-shadow:0 10px 30px rgba(0,0,0,.5);z-index:30;display:none}
.menu.show{display:block}
.menu{max-height:min(70vh,560px);overflow:auto}
.menu button{display:block;width:100%;text-align:left;border:0;background:transparent;padding:7px 10px;border-radius:6px}
.menu button:hover{background:var(--sel)}
.menu hr{border:0;border-top:1px solid var(--line);margin:4px 0}
.menu .danger{color:var(--bad)}
.drawer{position:fixed;top:0;right:0;bottom:0;width:360px;background:var(--panel);border-left:1px solid var(--line);transform:translateX(100%);transition:transform .2s;z-index:25;display:flex;flex-direction:column}
.drawer.show{transform:none}
/* Help: docs/USER_GUIDE.md, above dialogs so it can be read while one is open */
#help{width:min(520px,92vw);z-index:45;box-shadow:-12px 0 40px rgba(0,0,0,.35)}
#help .body{font-size:13px;line-height:1.55;padding:4px 20px 30px}
#help .body h1{font-size:18px;margin:14px 0 6px} #help .body h2{display:block;font-size:15px;margin:22px 0 6px;padding:12px 0 0;border:0;border-top:1px solid var(--line)}
#help .body h3{font-size:13px;margin:16px 0 4px} #help .body p{margin:8px 0} #help .body ul,#help .body ol{margin:6px 0;padding-left:20px}
#help .body li{margin:3px 0} #help .body code{background:var(--panel2);border-radius:4px;padding:1px 5px;font-size:12px}
#help .body table{border-collapse:collapse;margin:8px 0;font-size:12px} #help .body td,#help .body th{border:1px solid var(--line);padding:5px 7px;vertical-align:top;text-align:left}
#help .body a{color:#8fb4ff} #help .body .flash{animation:flash 1.6s}
@keyframes flash{0%{background:rgba(110,160,255,.28)}100%{background:transparent}}
#helpToc{margin:0 16px 4px;width:calc(100% - 32px)}
.helpq{display:inline-flex;align-items:center;justify-content:center;width:18px;height:18px;border-radius:50%;border:1px solid var(--line);background:none;color:var(--dim);
  font-size:11px;font-weight:700;cursor:pointer;padding:0;vertical-align:2px;margin-left:6px} .helpq:hover{color:var(--text);border-color:var(--accent)}
.drawer h2{font-size:15px;margin:0;padding:14px 16px;border-bottom:1px solid var(--line);display:flex;align-items:center}
.drawer .body{overflow:auto;padding:8px 16px;flex:1}
.pv-group{font-size:11px;text-transform:uppercase;letter-spacing:.06em;color:var(--dim);margin:12px 0 4px}
.pv-row{display:flex;gap:8px;font-size:13px;padding:2px 0}
.pv-row .i{color:var(--dim);width:30px;text-align:right;font-variant-numeric:tabular-nums}
.modal-bg{position:fixed;inset:0;background:rgba(0,0,0,.55);display:none;align-items:center;justify-content:center;z-index:40}
.modal-bg.show{display:flex}
.modal{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:18px;width:min(460px,92vw);max-height:88vh;display:flex;flex-direction:column;text-align:left}
.modal.wide{width:min(760px,94vw)}
.modal .scroll{overflow:auto;min-height:0;flex:1;margin:0 -6px;padding:0 6px;border-top:1px solid var(--line);border-bottom:1px solid var(--line)}
.modal h3{margin:0 0 10px;font-size:16px}
.modal p{color:var(--dim);margin:6px 0 12px}
.modal .row{display:flex;gap:8px;justify-content:flex-end;margin-top:14px}
.modal input:not([type=checkbox]){width:100%}
.modal input[type=checkbox]{margin-top:4px}
.toast{max-height:40vh;overflow:auto;position:fixed;top:14px;left:50%;transform:translateX(-50%);background:var(--panel2);border:1px solid var(--line);border-radius:10px;padding:9px 14px;z-index:50;display:none;max-width:80vw}
.toast.show{display:block}
.toast.err{border-color:var(--bad);color:#ffd0d0}
.toast.ok{border-color:var(--ok)}
.loading{padding:40px;color:var(--dim);text-align:center}
.loading.setup{flex:1;max-width:640px;margin:40px auto;padding:28px 32px;border:1px solid var(--line);border-radius:10px;background:var(--panel);color:var(--text)}
.loading.setup .k{color:var(--dim)}
kbd{font-size:11px;background:var(--panel2);border:1px solid var(--line);border-radius:4px;padding:0 4px}
</style>
</head>
<body>
<div class="app">
  <header>
    <h1>Channels Lineup</h1>
    <button class="ghost status" id="dataBtn" title="What was loaded from your DVR"><span class="dot" id="dvrDot"></span><span id="dvrStatus">Connecting…</span><span id="dataWarn" style="display:none" class="warnbadge">!</span> ▾</button>
    <button id="updateBtn" title="Check the DVR now for new and removed channels, file new ones by your rules, and save your collections">↻ Update Now</button>
    <span class="status" id="updStatus" title="Automatic updates: change in Settings"></span>
    <span class="spacer"></span>
    <label class="status" for="collSel">Collection</label>
    <select id="collSel" title="Channel collection to write to"></select>
    <button id="newColl" title="Create a new collection on the DVR">New…</button>
    <button id="sourcesBtn" title="Which sources go into your collections: include, exclude or dynamic; short labels">Sources…</button>
    <button id="managedBtn" title="Every collection this sorter writes, and its status">Collections…</button>
    <button id="previewBtn">Preview</button>
    <span class="dirty" id="dirty"></span>
    <button class="primary" id="saveBtn" disabled>Save to DVR</button>
  </header>
  <div class="toolbar">
    <div class="tgroup filters">
      <span class="k ftitle">Filter</span>
      <input type="search" id="search" placeholder="Name or number…  (/)" style="width:190px">
      <div class="chips" id="sourceChips"></div>
      <button id="statusPick" title="Show only channels in a given state"><span class="k">Status:</span> All ▾</button><span id="newChip" style="display:none"></span>
      <button class="link" id="clearFilters" style="display:none">Clear Filters</button>
    </div>
    <span class="spacer"></span>
    <div class="tgroup">
      <select id="jumpSel" title="Scroll to a group"><option value="">Jump to Group…</option></select>
      <button id="addGroupBtn" title="Add a group">+ Group</button>
      <button id="rulesBtn" title="The rules that decide which group a channel is filed into">Rules…</button>
      <button id="arrangeBtn" title="Reorder groups in a compact list">Arrange Groups</button>
      <button id="numMode" title="Type a number on each row, then sort by your numbers">#&nbsp;Number Rows</button>
      <button id="applyNums" class="primary" style="display:none" title="Re-order every group by the numbers you typed">Sort by My Numbers</button>
    </div>
    <div class="tgroup">
      <button class="ghost" id="moreBtn" title="More tools">•••</button>
      <button id="settingsBtn" title="Settings">⚙</button>
      <button id="helpBtn" title="Help: the User Guide">?</button>
    </div>
  </div>
  <div class="filterbar" id="filterBar" style="display:none"><span id="filterText"></span><span id="filterActions" style="display:inline-flex;gap:8px"></span></div>
  <div id="banner" style="display:none"></div>
  <div class="board" id="board"><div class="loading">Loading channels from your DVR…</div></div>
</div>

<div class="selbar" id="selbar">
  <span id="selCount"></span>
  <select id="moveTo"></select>
  <button id="moveBtn">Move</button>
  <button id="autoSel" title="File the selected channels into their best-matching groups">Auto-file</button>
  <button id="toTop" title="Move selected to the top of their group">Top</button>
  <button id="toBottom" title="Move selected to the bottom of their group">Bottom</button>
  <button id="reviewSel" style="display:none" title="Mark the selected channels as reviewed">Reviewed</button>
  <button id="forgetSel" style="display:none">Remove missing</button>
  <button class="ghost" id="clearSel">Clear (Esc)</button>
</div>

<div class="menu" id="menu"></div>
<div class="datapanel" id="dataPanel">
  <h4>Loaded from your DVR</h4>
  <div id="dataConn" class="dp-row"></div>
  <div class="dp-row"><b>Guide data</b><br><span id="guideStatus">Reading…</span><br><span class="k">The next 24 hours of listings, used to tell what kind of programs each channel airs.</span></div>
  <div class="dp-row"><b>Playlists</b><br><span id="m3uStatus">—</span><br><span class="k">Categories (group-title) read from your M3U sources' playlists.</span></div>
  <div class="dp-row"><b>Logos</b><br><span id="logoStatus">—</span></div>
  <div id="notes"></div>
  <div class="setbtns" style="margin-top:10px"><button id="reloadBtn" title="Reload sources and channels from the DVR">Reload Channels</button><button id="guideBtn" title="Fetch the next 24h of guide data again">Re-read Guide</button></div>
</div>
<div id="hovercard"></div>

<div class="drawer" id="drawer">
  <h2><span style="flex:1">Saved order preview</span><button class="ghost" id="closeDrawer">✕</button></h2>
  <div class="body" id="preview"></div>
</div>

<div class="drawer" id="help">
  <h2><span style="flex:1">Help</span><button class="ghost" id="closeHelp">✕</button></h2>
  <select id="helpToc"></select>
  <div class="body" id="helpBody">Loading…</div>
</div>
<div class="drawer" id="settings">
  <h2><span style="flex:1">Settings<button type="button" class="helpq" data-help="settings" title="Help">?</button></span><button class="ghost" id="closeSettings">✕</button></h2>
  <div class="body">
    <label class="setrow"><input type="checkbox" id="includeUnsorted" checked><span><b>Save Unsorted at the end</b><br><span class="k">Channels you haven't filed still appear, after your groups.</span></span></label>
    <label class="setrow"><input type="checkbox" id="autoNew" checked><span><b>Auto-file new channels</b><br><span class="k">When a source adds channels, file them by the rules. They stay flagged for review.</span></span></label>
    <label class="setrow"><input type="checkbox" id="playlistGroups" checked><span><b>Playlist groups become groups</b><br><span class="k">A playlist group no rule recognizes (e.g. “Anime”) gets a group of its own. Off: those channels are filed by guide data and name instead. Each group's rules are in its ⋯ menu → Rules….</span></span></label>
    <div class="setrow" style="cursor:default"><span style="flex:1"><b>Channels stacks duplicates by</b><br><span class="k" id="stackInfo">Match the "Stack Duplicates" setting in your Channels apps. Copies that Channels stacks into one guide entry aren't treated as duplicates to review.</span></span>
      <select id="stackMode"><option value="number">Channel number</option><option value="guide">Guide data</option></select></div>
    <h4>Channels DVR</h4>
    <div class="setcol"><span class="k">The DVR this app works with: its IP or hostname, with port 8089 (e.g. 192.168.1.50:8089).</span>
      <div style="display:flex;gap:6px;margin-top:8px"><input type="text" id="dvrAddr" style="flex:1" placeholder="192.168.1.50:8089"><button id="dvrConnect">Connect</button></div>
      <p class="k" id="dvrInfo" style="margin:6px 0 0"></p></div>
    <h4>Automatic Updates<button type="button" class="helpq" data-help="automatic-updates" title="Help">?</button></h4>
    <div class="setcol"><b>Check the DVR for changes</b><br><span class="k">Files new channels by your rules (flagged for review), keeps event sources current, and saves your collections. It never overwrites a collection that was edited in Channels, and doesn't save while you have unsaved changes here.</span>
      <select id="updEvery"><option value="">Default</option><option value="0">Off</option><option value="15">Every 15 minutes</option><option value="30">Every 30 minutes</option><option value="60">Every hour</option><option value="180">Every 3 hours</option><option value="360">Every 6 hours</option><option value="720">Every 12 hours</option><option value="1440">Once a day</option></select></div>
    <p class="k" id="updInfo"></p>
    <div id="updHistory"></div>
    <h4>Display</h4>
    <label class="setrow"><input type="checkbox" id="compactCols"><span><b>Compact columns</b><br><span class="k">Narrower columns and rows, so more groups fit on screen.</span></span></label>
    <h4>Layout file</h4>
    <div class="setbtns"><button id="exportBtn">Export layout…</button><button id="importBtn">Import layout…</button></div>
    <h4>About</h4>
    <p class="k" id="aboutLine">Channels Lineup</p>
    <div class="setbtns"><button id="diagBtn" title="A summary to paste into a bug report: versions, kinds of sources and counts, recent updates. No addresses or channel names.">Copy diagnostics…</button>
      <a href="https://github.com/orangator96/channels-lineup/issues/new/choose" target="_blank" rel="noopener" style="align-self:center;font-size:12px">Report a problem ↗</a></div>
    <h4>Danger zone</h4>
    <div class="setbtns"><button class="danger" id="resetBtn">Reset layout…</button></div>
    <p class="k" id="setInfo"></p>
  </div>
</div>

<div class="modal-bg" id="modalBg"><div class="modal" id="modal"></div></div>
<div class="toast" id="toast"></div>
<div id="busy" style="display:none"><span class="spin"></span><span id="busyText">Working…</span></div>
<input type="file" id="fileIn" accept="application/json" style="display:none">
<input type="file" id="m3uIn" accept=".m3u,.m3u8,audio/x-mpegurl,text/plain" style="display:none">

<script>
"use strict";
/* ---------- Constants ---------- */
const UNSORTED = "__unsorted", EXCLUDED = "__excluded";
const PALETTE = ["#4f8cff","#3ecf8e","#f5a524","#ef5b5b","#b67cff","#2fc6d6","#ff7ab6","#a3d35a","#ff9156","#8f9bb3","#5ad1a3","#e3c65b"];
// (filing rules, guide categories and playlist matching live on the server: src/updater.py)
const affiliateOf = c => String(c.raw?.Affiliate ?? c.raw?.affiliate ?? c.raw?.AffiliateName ?? "").trim();
// Rule "types" are internal keys; the group a type files into is remembered by id (layout.typeGroups),
// so renaming a group doesn't break auto-filing. New layouts name the Locals group "Local Stations".

/* ---------- State ---------- */
const S = {
  devices: [], channels: new Map(), // uid -> channel
  collections: [], coll: null,      // current collection object
  layout: null,                     // {groups:[{id,name,color}], members:{gid:[uid]}}
  selected: new Set(), lastClicked: null,
  filter: "", sources: new Set(), showHidden: false,
  dirty: false, dragUids: null, dragGroup: null,
  statuses: new Set(),              // Status filters that are on: a channel shows if it matches any of them
};
// S.status: the single-filter view of S.statuses (older code and tests set it)
Object.defineProperty(S, "status", { get: () => [...S.statuses][0] || "", set: v => { S.statuses = new Set(v ? [v] : []); } });
const hasStatus = k => S.statuses.has(k);
function setStatusFilter(k) { S.statuses = new Set(k ? [k] : []); render(); }
const $ = s => document.querySelector(s);
const fmtList = (xs, n = 3) => xs.length <= n ? xs.join(", ") : `${xs.slice(0, n).join(", ")} and ${xs.length - n} more`;
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const numVal = n => { const f = parseFloat(n); return isNaN(f) ? 1e9 : f; };
const newId = () => "g" + Math.random().toString(36).slice(2, 9);

/* ---------- API ---------- */
async function api(path, opts = {}) {
  const r = await fetch(path, { headers: { "Content-Type": "application/json" }, ...opts });
  const text = await r.text();
  if (!r.ok) { let why = null; try { why = JSON.parse(text).error; } catch {}
    const e = new Error(`${opts.method || "GET"} ${path} → ${r.status} ${text.slice(0, 200)}`); e.why = why; throw e; }
  try { return text ? JSON.parse(text) : null; } catch { return text; }
}

// Antenna tuner? Be strict: TVE-/M3U-/other prefixed sources never are; HDHomeRun device IDs are 8 hex digits.
// ---- Duplicates: the same channel on more than one source.
// Matched by Gracenote station ID, XMLTV guide id (tvg-id), or name ignoring "HD", "East/West", punctuation.
// layout.notDup: uids the user said aren't duplicates · layout.dupKeep: copies the user chose to keep
// layout.dupMoved: {uid: keeperUid} copies moved to Excluded because a better copy exists
const prioOf = c => S.priority?.get(c.deviceId) ?? 9999;
const stackMode = () => S.layout?.stackBy || S.stackFound?.value || "number";
// Stacks and duplicate sets are worked out on the server (analyze_dups in src/updater.py) whenever their inputs
// change; markDuplicates() just copies the latest answer onto the channel objects, so it stays instant.
//   stack: copies Channels shows as one guide entry ("Stack Duplicates"); c.stackOf = the copy that represents it
//   duplicate set: copies of the same channel on different sources, best first (source priority, favorite, HD)
S.analysis = null; S.analysisKey = null;
const analysisInputs = () => { const L = S.layout || {};
  return JSON.stringify({ notDup: L.notDup || [], excludedSources: L.excludedSources || [], dynamicSources: Object.fromEntries(Object.keys(L.dynamicSources || {}).map(k => [k, 1])), stackBy: L.stackBy || null, channels: S.channelsRev || 0 }); };
async function refreshAnalysis() {
  const key = analysisInputs(); S.analysisKey = key;
  const a = await api("/local/engine/analyze", { method: "POST", body: key });
  if (S.analysisKey === key) { S.analysis = a; markDuplicates(); }
}
function markDuplicates() {
  const a = S.analysis || { stackOf: {}, stackN: {}, sets: [] };
  for (const c of S.channels.values()) { c.stackOf = a.stackOf[c.uid] || null; c.stackN = a.stackN[c.uid] || 0; c.dup = false; c.dupOf = ""; }
  S.dupSetOf = new Map();
  for (const st of a.sets) {
    const list = st.uids.map(u => S.channels.get(u)).filter(Boolean);
    for (const c of list) { c.dup = true; c.dupOf = [...new Set(list.filter(x => x !== c).map(x => x.source))].join(", "); S.dupSetOf.set(c.uid, list); }
  }
}
const stackFollowers = uid => [...S.channels.values()].filter(c => c.stackOf === uid).map(c => c.uid);
function keeperOf(list, byPriority = false) {
  const keep = new Set(S.layout.dupKeep || []);
  const chosen = list.find(c => keep.has(c.uid)); if (chosen) return chosen;
  if (byPriority) return list[0];
  const inLineup = list.filter(c => groupOf(c.uid) !== EXCLUDED);
  if (inLineup.length === 1) return inLineup[0];   // reflect what's actually there
  return list[0];                                  // list is sorted best-first (priority, not hidden)
}
function locate(uid) { for (const [g, l] of Object.entries(S.layout.members)) { const i = l.indexOf(uid); if (i >= 0) return [g, i]; } return [UNSORTED, -1]; }
async function chooseCopy(uid) {
  await engineOp("keep", { uid }); // the server keeps this copy and moves the others to Excluded
  touch();
  toast(`Keeping ${S.channels.get(uid).name} from ${S.channels.get(uid).source}; other copies moved to Excluded.`, "ok");
}
function notADuplicate(uid) {
  const list = S.dupSetOf.get(uid) || [];
  S.layout.notDup = [...new Set([...(S.layout.notDup || []), uid])];
  S.layout.dupKeep = (S.layout.dupKeep || []).filter(u => u !== uid);
  const keeper = S.layout.dupMoved?.[uid] && S.channels.get(S.layout.dupMoved[uid]);
  if (keeper) { // put it back next to the copy it was hidden behind
    const [g, i] = locate(keeper.uid);
    if (g !== EXCLUDED) moveUids([uid], g, S.layout.members[g][i + 1] ?? null, false); else moveUids([uid], UNSORTED, null, false);
    delete S.layout.dupMoved[uid];
  }
  touch();
  toast(`${S.channels.get(uid).name} (${S.channels.get(uid).source}) won't be treated as a duplicate.`, "ok");
}
// Why does the sorter think these are the same channel? Evidence, strongest first.
function dupEvidence(list) {
  const ev = [];
  const st = new Map(); for (const c of list) if (c.raw?.Station) { const k = String(c.raw.Station); st.set(k, [...(st.get(k) || []), c]); }
  for (const [k, cs] of st) if (cs.length > 1) ev.push({ strength: "strong", text: `Same Gracenote station ID ${k}: ${cs.map(c => c.source).join(", ")}. Gracenote assigns one ID per station, so this is very reliable.` });
  const tv = new Map(); for (const c of list) if (c.tvgId) { const k = c.tvgId.toLowerCase(); tv.set(k, [...(tv.get(k) || []), c]); }
  for (const [k, cs] of tv) if (cs.length > 1) ev.push({ strength: "good", text: `Same guide ID (tvg-id “${k}”): ${cs.map(c => c.source).join(", ")}.` });
  const noId = list.filter(c => !c.raw?.Station);
  if (noId.length) {
    const nm = new Map(); for (const c of list) { const k = c.normName; nm.set(k, [...(nm.get(k) || []), c]); }
    for (const [k, cs] of nm) if (cs.length > 1 && cs.some(c => !c.raw?.Station))
      ev.push({ strength: "weak", text: `Same name (“${cs.map(c => c.name).join("” / “")}”, compared ignoring HD, East/West and punctuation). ${noId.map(c => c.source).join(", ")} ${noId.length === 1 ? "has" : "have"} no Gracenote ID to confirm it.` });
  }
  const strength = ev.some(e => e.strength === "strong") ? "strong" : ev.some(e => e.strength === "good") ? "good" : "weak";
  return { ev, strength };
}
function openDupMenu(uid) { openDupDialog(uid); }
function openDupDialog(uid) {
  markDuplicates();
  const list = S.dupSetOf.get(uid); if (!list) return;
  const keeper = keeperOf(list), decided = dupDecided(S.channels.get(uid));
  const { ev, strength } = dupEvidence(list);
  const label = { strong: ["Very likely the same channel", "var(--ok)"], good: ["Probably the same channel", "var(--accent)"], weak: ["Possibly the same channel: check below", "var(--warn)"] }[strength];
  const where = c => { const g = groupOf(c.uid); return g === EXCLUDED ? "Excluded" : g === UNSORTED ? "Unsorted" : (S.layout.groups.find(x => x.id === g)?.name || "?"); };
  const prio = c => { const i = S.priority.get(c.deviceId); const p = S.priorityRaw?.get(c.deviceId);
    return i == null ? "?" : `#${i + 1} of ${S.devices.length}${p != null ? ` <span class="k">(stored ${p})</span>` : ""}`; };
  const best = list[0];
  const status = c => {
    const inLineup = groupOf(c.uid) !== EXCLUDED;
    const parts = [];
    if (c === keeper && decided) parts.push(`<span style="color:var(--ok)">✓ kept (your choice)</span>`);
    else if (inLineup) parts.push(`<span style="color:var(--ok)">● in your lineup</span>`);
    else parts.push(`<span class="k">○ excluded</span>`);
    if (c === best && !(c === keeper && decided)) parts.push(`<span class="k">top priority</span>`);
    if (c.hidden) parts.push(`<span style="color:var(--warn)">hidden on the DVR</span>`);
    return parts.join(" · ");
  };
  const fields = [
    ["Number", c => esc(c.number)],
    ["Name", c => esc(c.name) + (c.callsign && c.callsign !== c.name ? ` <span class="k">(${esc(c.callsign)})</span>` : "")],
    ["Gracenote ID", c => esc(c.raw?.Station || "—")],
    ["Affiliate", c => esc(affiliateOf(c) || "—")],
    ["Guide (24h)", c => c.guide ? esc(c.guideSummary || "") : "—"],
    ["Playlist group", c => esc(c.m3uGroup || "—")],
    ["Description", c => c.m3uDesc ? `<span class="k">${esc(c.m3uDesc.slice(0, 120))}${c.m3uDesc.length > 120 ? "…" : ""}</span>` : "—"],
    ["Source priority", c => prio(c) + (c === best ? " <b>(top)</b>" : "")],
    ["Now in", c => esc(where(c))],
  ];
  const head = list.map(c => `<th style="text-align:left;padding:6px 8px;vertical-align:top;min-width:150px">
      ${c.logo ? `<img src="${esc(logoSrc(c.logo))}" class="${S.logoTone?.[c.logo] === "dark" ? "darklogo" : ""}" style="height:34px;max-width:110px;object-fit:contain;border-radius:5px;padding:3px 6px;display:block;margin-bottom:6px" onerror="this.remove()">` : ""}
      <span class="srcdot" style="display:inline-block;width:9px;height:9px;border-radius:50%;background:${srcColor(c.deviceId)}"></span> ${esc(c.source)}
      <div style="font-size:12px;margin-top:3px">${status(c)}</div></th>`).join("");
  const body = fields.map(([k, f]) => `<tr><td class="k" style="padding:4px 8px;white-space:nowrap;vertical-align:top">${k}</td>${list.map(c => `<td style="padding:4px 8px;vertical-align:top">${f(c)}</td>`).join("")}</tr>`).join("");
  const actions = `<tr><td></td>${list.map(c => `<td style="padding:8px 8px 2px;vertical-align:top">
      <button class="${c === keeper ? "" : "primary"}" data-keep="${esc(c.uid)}" style="width:100%;margin-bottom:6px">${c === keeper ? (decided ? "Kept ✓" : (groupOf(c.uid) !== EXCLUDED ? "Confirm keeping this" : "Keep this one")) : "Keep this one"}</button>
      <button class="ghost" data-notdup="${esc(c.uid)}" style="width:100%;font-size:12px">Not a duplicate</button></td>`).join("")}</tr>`;
  modal(`<h3>Duplicate check: ${esc(S.channels.get(uid).name)}${helpLink("duplicates-and-stacks")}</h3>
    <p style="margin:4px 0 8px"><b style="color:${label[1]}">${label[0]}.</b></p>
    <ul style="margin:0 0 10px;padding-left:18px">${ev.map(e => `<li style="margin:3px 0">${esc(e.text)}</li>`).join("")}</ul>
    <div class="scroll" style="border:1px solid var(--line);border-radius:8px"><table style="border-collapse:collapse;width:100%;font-size:13px">
      <thead><tr><th></th>${head}</tr></thead><tbody>${body}${actions}</tbody></table></div>
    <p class="k" style="margin-top:8px">Keeping a copy moves the others to Excluded. “Not a duplicate” keeps that copy as a separate channel in your lineup.</p>
    <div class="row"><button data-cancel>Close</button><button class="primary" data-ok style="display:none">OK</button></div>`, () => {}, true);
  $("#modal").onclick = e => {
    const k = e.target.closest("[data-keep]"), n = e.target.closest("[data-notdup]");
    if (k) { $("#modalBg").classList.remove("show"); chooseCopy(k.dataset.keep); }
    if (n) { $("#modalBg").classList.remove("show"); notADuplicate(n.dataset.notdup); }
  };
}
async function loadAll() {
  // channels, playlist categories and the rules' guesses all come from the server, in one call
  const [snap, collections, cfg] = await Promise.all([api("/local/engine/channels?reload=1"), api("/dvr/collections/channels"), api("/local/config")]);
  S.devices = snap.devices || [];
  // The DVR lists sources in priority order (highest first): that order is the ranking. The numbers it stores
  // ("device.priority.<id>") are only shown for reference.
  S.priority = new Map(S.devices.map((d, i) => [d.DeviceID, i])); S.priorityFrom = "your DVR's source order";
  S.priorityRaw = new Map(Object.entries(snap.priorityRaw || {}));
  S.stackFound = snap.stackFound || null;
  S.collections = Array.isArray(collections) ? collections : [];
  $("#dvrDot").className = "dot ok";
  $("#dvrStatus").textContent = `${cfg.dvr.replace(/^https?:\/\//, "")} · ${S.devices.length} source${S.devices.length === 1 ? "" : "s"}`; S.dvrAddr = cfg.dvr;
  S.version = cfg.version; S.build = cfg.build || {}; S.python = cfg.python; S.dvrFrom = cfg.dvrFrom; S.dvrDefault = cfg.dvrDefault; S.dvrDefaultFrom = cfg.dvrDefaultFrom;
  showDvrSetting();
  $("#aboutLine").innerHTML = `Channels Lineup ${esc(versionText())} · <a href="#" id="aboutLink">About…</a>`;
  S.offline = new Map(Object.entries(snap.offline || {})); // a source that errors or comes back empty is offline, not emptied
  S.hiddenUids = new Set(snap.hiddenUids || []); S.hiddenKeys = new Set(snap.hiddenKeys || []); // hidden on the DVR = doesn't exist
  S.channels.clear();
  for (const c of snap.channels || []) S.channels.set(c.uid, { ...c, hidden: false });
  S.channelsRev = (S.channelsRev || 0) + 1;
  $("#dataConn").innerHTML = `<b>Connected</b> to ${esc(cfg.dvr)}: ${S.devices.length} sources, ${S.channels.size} channels`;
  S.m3uSummary = snap.m3uSummary || ""; S.refSummary = snap.refSummary || "";
  if (snap.refError) toast("Category playlist failed: " + snap.refError, "err");
}
// Where your rules put each channel (computed on the server whenever the layout or channel data changes)
function takeGuesses(r) {
  if (r.guesses) S.guesses = r.guesses;
  if (r.guessesAsIs) S.guessesAsIs = r.guessesAsIs;
  if (r.guideTypes) for (const c of S.channels.values()) c.guideType = r.guideTypes[c.uid] || null;
}
// Playlist / guide results recomputed on the server: copy them onto our channel objects
function mergeDerived(byUid) {
  for (const [u, d] of Object.entries(byUid || {})) { const c = S.channels.get(u); if (c) Object.assign(c, d); }
  S.channelsRev = (S.channelsRev || 0) + 1; // e.g. a playlist's tvg-ids can change duplicate matches
}
// Profile every channel from the DVR's Gracenote guide data (what it airs over the next 24h)
let guidePromise = null;
function loadGuide(refresh = false) {
  guidePromise = (async () => {
    $("#guideStatus").textContent = "Reading guide data…";
    try {
      const r = await api("/local/engine/guide" + (refresh ? "?refresh=1" : ""));
      mergeDerived(r.channels); takeGuesses(r);
      const g = r.guide || {}; g.typed = Object.keys(r.guideTypes || {}).length;
      $("#guideStatus").textContent = g.available ? `Listings found for ${g.withListings} channels; ${g.typed} of them air mostly one kind of program, which was used to categorize them.` : "Guide data unavailable. Channels are categorized by playlists and names only.";
      if (!g.available) console.warn("guide profile notes", g.notes);
      render();
    } catch (e) { $("#guideStatus").textContent = "Guide data unavailable"; console.warn(e); }
  })();
  return guidePromise;
}
// A "category playlist" (e.g. a FastChannels feed): labels channels that have no group yet, on any source.
async function loadRefM3U(url, quiet = false) {
  try {
    const r = await api("/local/engine/ref-m3u", { method: "POST", body: JSON.stringify({ url }) });
    mergeDerived(r.channels); takeGuesses(r); S.refSummary = r.summary;
    if (!quiet) { toast(S.refSummary + ". Run Auto-group to use them.", "ok"); render(); }
  } catch (e) { toast("Category playlist failed: " + e.message, "err"); }
}

/* ---------- Layout persistence ---------- */
// The server applies the layout to the DVR's channels (new / missing channels, event sources, the collection's
// items: Lineup in src/updater.py) and hands back the result; we show it.
function adoptLayout(r) {
  const dirty = S.dirty;
  S.layout = r.layout;
  for (const [u, c] of [...S.channels]) if (c.missing) S.channels.delete(u);
  for (const c of r.missing || []) S.channels.set(c.uid, c);
  S.keyOverride = new Map(Object.entries(r.keyOverride || {}));
  takeGuesses(r);
  S.dirty = dirty;
  if (r.deleted?.length) S.deletedWarn = `${fmtList(r.deleted.map(n => `“${n}”`))} ${r.deleted.length === 1 ? "was" : "were"} deleted in Channels, so the app stopped saving ${r.deleted.length === 1 ? "it" : "them"}. Use the group's ⋯ menu to recreate or stop.`;
  return r;
}
// "Working…" while something takes more than a moment (shown after 250 ms, so quick actions don't flicker)
let busyN = 0, busyTimer = null;
async function busy(label, fn) {
  busyN++; $("#busyText").textContent = label;
  if (!busyTimer) busyTimer = setTimeout(() => { if (busyN) $("#busy").style.display = ""; }, 250);
  try { return await (typeof fn === "function" ? fn() : fn); }
  finally { if (!--busyN) { clearTimeout(busyTimer); busyTimer = null; $("#busy").style.display = "none"; } }
}
const OP_LABELS = { apply: "Moving channels…", propose: "Working out where channels go…", sort: "Sorting…", "file-new": "Filing new channels…", "file-selected": "Filing…",
  open: "Applying your layout…", reset: "Resetting…", save: "Saving to the DVR…", plan: "Preparing the save…", keep: "Updating…", match: "Reading the collection…" };
async function engineOp(op, body = {}) {
  return busy(OP_LABELS[op] || "Working…", async () => {
    await flushLayout();
    return adoptLayout(await api("/local/engine/" + op, { method: "POST", body: JSON.stringify(body) }));
  });
}
// After a change that affects which channels belong where (sources, import, reset): let the server re-apply the layout
async function reapplyLayout() { S.dirty = true; persistLayout(); await engineOp("open"); render(); }
// Forget missing channels entirely (they stop being saved)
function forgetMissing(uids) {
  uids = uids.filter(u => S.channels.get(u)?.missing);
  for (const l of Object.values(S.layout.members)) for (const u of uids) { const i = l.indexOf(u); if (i >= 0) l.splice(i, 1); }
  for (const u of uids) { S.channels.delete(u); S.selected.delete(u); }
  S.layout.known = [...S.channels.keys()];
  S.layout.knownInfo = Object.fromEntries(Object.entries(S.layout.knownInfo || {}).filter(([u]) => S.channels.has(u)));
  return uids.length;
}
// ---- Dynamic sources: channels come and go (e.g. live events); the sorter owns their group
const dynCfg = devId => S.layout?.dynamicSources?.[devId];
const isDyn = c => !!(c && dynCfg(c.deviceId));
function devName(id) { const d = S.devices.find(d => d.DeviceID === id); return d ? (d.FriendlyName || id) : id; }
function dynamicGroupInfo(gid) {
  const g = S.layout.groups.find(g => g.id === gid); const lines = [];
  const srcs = Object.entries(S.layout.dynamicSources || {}).filter(([, c]) => c.group === gid);
  if (srcs.length) {
    const sortName = (SORTS.find(x => x[0] === (srcs[0][1].sort || "number")) || [, "number"])[1].toLowerCase();
    lines.push(`Auto: ${srcs.map(([d]) => esc(devName(d))).join(", ")} · sorted by ${esc(sortName)}`);
  }
  const st = saveToOf(g), cname = esc(g?.collName || g?.name);
  if (g?.collState === "deleted") lines.push(`<span style="color:var(--warn)">“${cname}” was deleted in Channels: not saved separately (⋯ to recreate or stop)</span>`);
  else if (st === "own") lines.push(`Saved only to separate collection “${cname}”`);
  else if (st === "both") lines.push(`Also saved to separate collection “${cname}”`);
  return lines.join("<br>");
}
const isNew = uid => S.layout?.pendingNew?.includes(uid);
// Pinned = placed by you; rules (re-file, auto-group) never move it. Moving to Unsorted unpins.

// Needs review: new arrivals, duplicates nobody has decided on, missing channels not yet acknowledged.
function reviewReasons(c) {
  if (!c || srcOff(c) || isDyn(c)) return [];
  const r = [];
  if (isNew(c.uid)) r.push("new");
  if (c.dup) { const list = S.dupSetOf?.get(c.uid) || []; if (!list.some(x => (S.layout.dupKeep || []).includes(x.uid))) r.push("duplicate"); }
  if (c.missing && !(S.layout.missingAck || []).includes(c.uid)) r.push("missing");
  return r;
}
const needsReview = c => reviewReasons(c).length > 0;
const dupDecided = c => (S.dupSetOf?.get(c.uid) || []).some(x => (S.layout.dupKeep || []).includes(x.uid));
function markAllReviewed(uids) {
  markReviewed(uids);
  for (const u of uids) {
    const c = S.channels.get(u); if (!c) continue;
    if (c.dup) { const list = S.dupSetOf.get(u); if (list && !list.some(x => (S.layout.dupKeep || []).includes(x.uid))) S.layout.dupKeep = [...(S.layout.dupKeep || []), keeperOf(list).uid]; }
    if (c.missing) S.layout.missingAck = [...new Set([...(S.layout.missingAck || []), u])];
  }
}
function markReviewed(uids) {
  if (!S.layout.pendingNew?.length) return;
  const drop = new Set(uids); S.layout.pendingNew = S.layout.pendingNew.filter(u => !drop.has(u));

}
let saveTimer = null;
function persistLayout() {
  clearTimeout(saveTimer);
  saveTimer = setTimeout(writeLayout, 400);
}
// The layout carries a revision; the server refuses a stale write (the scheduled update changed it meanwhile).
async function writeLayout() {
  clearTimeout(saveTimer); saveTimer = null;
  if (!S.layout) return;
  S.layout.unsaved = !!S.dirty; // the scheduled update won't write to the DVR while you have unsaved changes
  try {
    const r = await api("/local/layout", { method: "PUT", body: JSON.stringify(S.layout) });
    if (r?.rev) S.layout.rev = r.rev;
  } catch (e) {
    if (/→ 409/.test(e.message)) { toast("Your channels were just updated in the background. Reloading…", "err"); return reloadAfterUpdate(); }
    toast("Couldn't save layout: " + e.message, "err");
  }
}
async function flushLayout() { if (saveTimer) await writeLayout(); }
// A message that needs a decision, shown above the board
function banner(html, actions = []) {
  const el = $("#banner");
  if (!html) { el.style.display = "none"; el.innerHTML = ""; return; }
  el.innerHTML = `<span class="msg">${html}</span>` + actions.map((a, i) => `<button data-bi="${i}" class="${a.primary ? "primary" : ""}">${esc(a.label)}</button>`).join("") + `<button class="ghost" data-bi="x" title="Dismiss">✕</button>`;
  el.style.display = "";
  el.onclick = e => { const b = e.target.closest("[data-bi]"); if (!b) return; banner(""); if (b.dataset.bi !== "x") actions[+b.dataset.bi].run(); };
}
function staleBanner() {
  const off = new Set(Object.keys(S.offline ? Object.fromEntries(S.offline) : {}));
  const gone = [...S.channels.values()].filter(c => c.missing && !off.has(c.deviceId));
  if (!gone.length) return banner("");
  const names = gone.slice(0, 4).map(c => c.name).join(", ");
  banner(`<b>${gone.length} channel${gone.length === 1 ? " is" : "s are"} no longer on the DVR</b> (${esc(names)}${gone.length > 4 ? "…" : ""}), for example ended events or removed channels. They're marked missing and keep their places until you remove them.`,
    [{ label: `Remove ${gone.length}`, primary: true, run: () => { const n = forgetMissing(gone.map(c => c.uid)); touch(); toast(`Removed ${n} missing channel${n === 1 ? "" : "s"}`, "ok"); } },
     { label: "Show them", run: () => setStatusFilter("missing") }]);
}
function touch() { S.dirty = true; persistLayout(); render(); }

/* ---------- Grouping helpers ---------- */
function groupOf(uid) { for (const [g, l] of Object.entries(S.layout.members)) if (l.includes(uid)) return g; return UNSORTED; }
// The category the server's rules give this channel (and why); asIs = use M3U group names unchanged
function guessType(c, asIs = false) { // → the group's name ("X (new group)" if it doesn't exist yet)
  const r = (asIs ? S.guessesAsIs : S.guesses)?.[c.uid]; c.why = r ? r.why : "no rule matched"; return r ? r.label : null;
}
function groupNamed(name) { // find a group by name, or add one (Sources… → new group for an event source)
  let g = S.layout.groups.find(g => g.name.toLowerCase() === name.toLowerCase());
  if (!g) { g = { id: newId(), name, color: PALETTE[S.layout.groups.length % PALETTE.length] }; S.layout.groups.push(g); S.layout.members[g.id] = []; }
  return g;
}
function moveUids(uids, toGid, beforeUid = null, review = true) {
  uids = uids.filter(u => S.channels.has(u));
  uids = [...new Set(uids.flatMap(u => [u, ...stackFollowers(u)]))]; // stacked copies travel with their main copy
  if (review) S.layout.tipSeen = true;
  const locked = uids.filter(u => { const cfg = dynCfg(S.channels.get(u).deviceId); return cfg && cfg.group !== toGid && toGid !== EXCLUDED; });
  if (locked.length) {
    uids = uids.filter(u => !locked.includes(u));
    toast(`${locked.length} channel${locked.length === 1 ? " belongs" : "s belong"} to a dynamic source and stay${locked.length === 1 ? "s" : ""} in its group. Change that in Sources….`, "err");
  }
  if (review) markReviewed(uids);
  const moving = new Set(uids);
  if (beforeUid && moving.has(beforeUid)) {
    const d = S.layout.members[toGid] || []; let i = d.indexOf(beforeUid);
    while (i >= 0 && i < d.length && moving.has(d[i])) i++;
    beforeUid = i >= 0 && i < d.length ? d[i] : null;
  }
  for (const l of Object.values(S.layout.members)) for (const u of uids) { const i = l.indexOf(u); if (i >= 0) l.splice(i, 1); }
  const dest = S.layout.members[toGid] ||= [];
  let at = beforeUid ? dest.indexOf(beforeUid) : -1;
  if (at < 0) at = dest.length;
  dest.splice(at, 0, ...uids);
}
const SORTS = [
  ["number", "Channel number"], ["name", "Name (A–Z)"], ["name-desc", "Name (Z–A)"], ["source", "Source, then number"],
  ["callsign", "Call sign"], ["favorite", "Favorites first"], ["hd", "HD first"], ["mine", "My numbers"], ["reverse", "Reverse current order"],
];
// Sorting a group by channel number, name, source… happens on the server (Lineup.sort_list)
async function sortGroups(gids, by) { await engineOp("sort", { gids, by }); }
// ---- "My numbers": user-assigned positions, remembered in layout.ord
function ordVal(uid, pos) {
  const v = parseFloat(S.layout.ord?.[uid]);
  return isFinite(v) ? v : 1e12 + (pos ? pos.get(uid) : 0); // unnumbered rows go last, in current order
}
function renumber(gid, force = false) {
  const l = S.layout.members[gid] || []; S.layout.ord ||= {};
  const vals = l.map(u => parseFloat(S.layout.ord[u]));
  const ok = vals.every(isFinite) && vals.every((v, i) => i === 0 || v >= vals[i - 1]);
  if (ok && !force) return; // numbers still describe the current order: keep them
  l.forEach((u, i) => S.layout.ord[u] = String((i + 1) * 10));
}
function allGids() { return [UNSORTED, ...S.layout.groups.map(g => g.id), EXCLUDED]; }

/* ---------- Collection I/O ---------- */
function collName(c) { return c.name || c.title || c.slug; }
function fillCollSel() {
  const sel = $("#collSel");
  sel.innerHTML = S.collections.length ? "" : `<option value="">(no collections yet)</option>`;
  for (const c of S.collections) sel.insertAdjacentHTML("beforeend", `<option value="${esc(c.slug)}">${esc(collName(c))} (${(c.items || []).length})</option>`);
  // Remembered by slug (the DVR's id for the collection); fall back to the remembered name.
  let want = null;
  if (S.layout.collection) {
    const bySlug = S.collections.find(c => c.slug === S.layout.collection);
    const byName = S.layout.collectionName && S.collections.filter(c => collName(c) === S.layout.collectionName);
    if (bySlug) want = bySlug.slug;
    else if (byName && byName.length === 1) { want = byName[0].slug; S.layout.collection = want; persistLayout(); }
    else S.missingWarn = `The collection you were editing (“${S.layout.collectionName || S.layout.collection}”) isn't on the DVR any more — it may have been renamed or deleted. Pick one before saving.`;
  } else want = (S.collections.find(c => /all/i.test(collName(c))) || S.collections[0] || {}).slug;
  if (!want) sel.insertAdjacentHTML("afterbegin", `<option value="" selected>(choose a collection)</option>`);
  sel.value = want || "";
  S.coll = S.collections.find(c => c.slug === sel.value) || null;
  if (S.coll && (S.layout.collection !== S.coll.slug || S.layout.collectionName !== collName(S.coll))) {
    S.layout.collection = S.coll.slug; S.layout.collectionName = collName(S.coll); persistLayout();
  }
  updateSaveBtn();
}
// dynamic group saved to its own collection? -> {name, slug} config on the source(s) that feed it
// ---- Where each group is saved: group.saveTo = "main" (default) | "own" | "both".
// A separate collection is tracked on the group: collSlug / collName, collState = "deleted" if removed in Channels.
// layout.lastSaved[slug] = the items the sorter last wrote, to notice edits made in Channels.
const saveToOf = g => g?.saveTo || "main";
const inMain = gid => { const g = S.layout.groups.find(g => g.id === gid); return !g || saveToOf(g) !== "own"; };
function ownCollFor(gid) {
  const g = S.layout.groups.find(g => g.id === gid);
  return g && saveToOf(g) !== "main" && g.collState !== "deleted" ? { collName: g.collName || g.name, collSlug: g.collSlug } : null;
}
function mainName() { return S.coll ? collName(S.coll) : "the main collection"; }
function setSaveTo(g, v) {
  g.saveTo = v;
  if (v !== "main" && g.collState === "deleted") { delete g.collState; delete g.collSlug; } // choosing separate again = recreate
  touch();
}
// What a save will write (the server builds it: Lineup.plan): [{main, group, slug, name, items, create, adopt, edited}]
async function savePlan() {
  const r = await engineOp("plan");
  S.planSections = r.sections || [];
  return r.plan.map(p => ({ ...p, group: S.layout.groups.find(g => g.id === p.gid) || null }));
}
async function saveToDVR() {
  if (!S.coll) return toast("Pick or create a collection first", "err");
  const btn = $("#saveBtn"); btn.disabled = true; btn.textContent = "Saving…";
  try {
    const r = await engineOp("save");
    const done = (r.done || []).map(d => `${d.items} to “${d.name}”`);
    S.collections = r.collections || S.collections;
    S.coll = S.collections.find(c => c.slug === S.coll.slug) || S.coll;
    if (r.error) { toast(`Save failed${done.length ? ` after saving ${done.join(", ")}` : ""}: ${r.error}`, "err"); persistLayout(); }
    else { S.dirty = false; persistLayout(); toast("Saved " + done.join(" · "), "ok"); }
    const made = (r.done || []).filter(d => d.created).map(d => `“${d.name}”`);
    if (made.length) note(enableTip(made), "warn");
    fillCollSel(); render();
  } catch (e) { toast("Save failed: " + e.message, "err"); }
  finally { btn.textContent = "Save to DVR"; updateSaveBtn(); }
}
// A collection made through the API exists on the DVR but isn't shown in the Channels apps until it's added there
const enableTip = names => `New collection${names.length === 1 ? "" : "s"} ${fmtList(names)}: to see ${names.length === 1 ? "it" : "them"} in your Channels apps, open the DVR's web admin, Settings → Channel Collections → Add Collection, and add ${names.length === 1 ? "it" : "each one"}.`;
async function createCollection(name) {
  const c = await api("/dvr/collections/channels/new", { method: "POST", body: JSON.stringify({ name }) });
  S.collections = await api("/dvr/collections/channels");
  S.layout.collection = c.slug; S.layout.collectionName = name; persistLayout(); fillCollSel(); S.dirty = true; render();
  toast(`Created “${name}”. Click Save to fill it.`, "ok"); note(enableTip([`“${name}”`]), "warn");
}
function updateSaveBtn() {
  $("#saveBtn").disabled = !S.coll;
  $("#dirty").textContent = S.dirty ? "● unsaved changes" : "";
}

/* ---------- Rendering ---------- */
const srcOff = c => !!S.layout?.excludedSources?.includes(c.deviceId);
const STATUSES = [
  ["review", "Needs Review", "new, undecided duplicates and missing"],
  ["new", "New", "arrived since you last opened the sorter"],
  ["dup", "Undecided Duplicates", "on several sources, no copy chosen yet"],
  ["dupall", "All Duplicates", "including ones you've decided"],
  ["missing", "Missing", "no longer on the DVR"],
  ["stacked", "Stacked", "copies Channels shows as one entry"],
];
function statusMatch(c, st) {
  if (st === "review") return needsReview(c);
  if (st === "new") return isNew(c.uid);
  if (st === "dup") return c.dup && !dupDecided(c);
  if (st === "dupall") return c.dup;
  if (st === "missing") return c.missing;
  if (st === "stacked") return !!c.stackN;
  return true;
}
function visible(c) {
  if (srcOff(c)) return false;
  if (S.statuses.size && ![...S.statuses].some(k => statusMatch(c, k))) return false;
  if (!S.showHidden && c.hidden && !isNew(c.uid)) return false;
  if (S.sources.size && !S.sources.has(c.deviceId)) return false;
  if (S.filter) { const f = S.filter; return c.name.toLowerCase().includes(f) || String(c.number).includes(f) || c.callsign.toLowerCase().includes(f); }
  return true;
}
function chHTML(c) {
  const logo = c.logo ? `<div class="logo${S.logoTone?.[c.logo] === "dark" ? " darklogo" : ""}"><img src="${esc(logoSrc(c.logo))}" data-u="${esc(c.logo)}" loading="lazy" alt="" onload="checkLogo(this)" onerror="logoFallback(this)"></div>` : "";
  const ov = S.layout.ord?.[c.uid] ?? "", bad = ov !== "" && !isFinite(parseFloat(ov));
  const ord = S.numberMode ? `<input type="text" class="ord${bad ? " bad" : ""}" data-uid="${esc(c.uid)}" inputmode="decimal" value="${esc(S.layout.ord?.[c.uid] ?? "")}" title="Your number for this row. Rows are re-ordered when you click Sort by my numbers.">` : "";
  return `<div class="ch${S.selected.has(c.uid) ? " sel" : ""}${c.hidden || c.missing ? " hidden" : ""}${S.numberMode ? " numbering" : ""}" draggable="${S.numberMode ? "false" : "true"}" data-uid="${esc(c.uid)}">
    ${ord}${logo}<div class="num">${esc(c.number)}</div><div class="nm">${esc(c.name)}</div>
    ${c.missing ? `<span class="pill miss${(S.layout.missingAck || []).includes(c.uid) ? " ok" : ""}">missing</span>` : ""}
    ${isNew(c.uid) ? `<span class="pill new">new</span>` : ""}
    ${c.stackN ? `<span class="pill stack" title="${c.stackOf ? "Stacked with " + esc(S.channels.get(c.stackOf)?.source || "") + "'s copy: Channels shows them as one guide entry" : "Stacked: Channels shows these " + c.stackN + " copies as one guide entry"}">${c.stackOf ? "stacked" : "×" + c.stackN}</span>` : ""}
    ${c.dup ? `<span class="pill dup dupbtn${dupDecided(c) ? " ok" : ""}" data-uid="${esc(c.uid)}" title="Click to compare the copies">dup</span>` : ""}
    ${S.devices.length > 1 ? `<span class="pill src" title="${esc(c.source)}"><i style="background:${srcColor(c.deviceId)}"></i><span class="srclbl">${esc(srcLabel(c.deviceId))}</span></span>` : ""}</div>`;
}
// Dark logos (black on transparent) vanish on the dark background; detect them and give only those a light tile
const logoSrc = u => /^https?:\/\//.test(u) ? "/local/img?u=" + encodeURIComponent(u) : u;
// If the sorter's copy of a logo fails, load it straight from its address; only give up if that fails too
function logoFallback(img) {
  if (!img.dataset.fb && img.dataset.u) { S.logoFallbacks = (S.logoFallbacks || 0) + 1; scheduleLogoNote(); img.dataset.fb = "1"; img.removeAttribute("onload"); img.src = img.dataset.u; return; }
  img.parentNode?.remove();
}
let logoNoteTimer;
function scheduleLogoNote() { clearTimeout(logoNoteTimer); logoNoteTimer = setTimeout(async () => {
  let why = ""; try { why = (await api("/local/config")).imgError || ""; } catch {}
  $("#logoStatus").innerHTML = `${S.logoOk || 0} analyzed${S.logoFallbacks ? ` · <span style="color:var(--warn)">${S.logoFallbacks} couldn't be fetched by the sorter and were loaded directly (no dark-logo fix or zoom for those)</span>${why ? `<br><span class="k">Reason: ${esc(why)}</span>` : ""}` : ""}`;
}, 1500); }
function checkLogo(img) {
  const u = img.dataset.u; if (!u) return; if (!img.dataset.fb) { S.logoOk = (S.logoOk || 0) + 1; scheduleLogoNote(); } S.logoTone ||= {}; S.logoTrim ||= {};
  if (!S.logoTone[u]) {
    try {
      const nw = img.naturalWidth || 80, nh = img.naturalHeight || 60, W = 80, H = Math.max(8, Math.round(80 * nh / nw));
      const cv = document.createElement("canvas"); cv.width = W; cv.height = H; const x = cv.getContext("2d", { willReadFrequently: true });
      x.drawImage(img, 0, 0, W, H); const d = x.getImageData(0, 0, W, H).data;
      let sum = 0, n = 0, x0 = W, y0 = H, x1 = -1, y1 = -1;
      for (let yy = 0; yy < H; yy++) for (let xx = 0; xx < W; xx++) { const k = (yy * W + xx) * 4; if (d[k + 3] > 40) {
        sum += (0.2126 * d[k] + 0.7152 * d[k + 1] + 0.0722 * d[k + 2]) / 255; n++;
        if (xx < x0) x0 = xx; if (xx > x1) x1 = xx; if (yy < y0) y0 = yy; if (yy > y1) y1 = yy; } }
      const opaque = n / (W * H), lum = n ? sum / n : 1;
      S.logoTone[u] = n && lum < 0.28 && opaque < 0.85 ? "dark" : "light";
      // visible part of the logo (normalized), to zoom past transparent padding
      if (n && x1 > x0 && y1 > y0) S.logoTrim[u] = { a: nw / nh, x0: x0 / W, y0: y0 / H, x1: (x1 + 1) / W, y1: (y1 + 1) / H };
    } catch { S.logoTone[u] = "light"; }
  }
  if (S.logoTone[u] === "dark") img.parentNode?.classList.add("darklogo");
  const t = S.logoTrim[u]; if (!t) return;
  const W = img.clientWidth, H = img.clientHeight; if (!W || !H) return;
  const dw = Math.min(W, H * t.a), dh = dw / t.a, cw = (t.x1 - t.x0) * dw, ch = (t.y1 - t.y0) * dh;
  const s = Math.max(1, Math.min(W * 0.94 / cw, H * 0.9 / ch, 4));
  if (s < 1.05) return;
  const dx = ((t.x0 + t.x1) / 2 - 0.5) * dw, dy = ((t.y0 + t.y1) / 2 - 0.5) * dh;
  img.style.transform = `scale(${s.toFixed(3)}) translate(${(-dx).toFixed(1)}px, ${(-dy).toFixed(1)}px)`;
}
function cardHTML(c) {
  const row = (k, v) => v ? `<div><span class="k">${k}:</span> ${v}</div>` : "";
  const moved = S.layout.dupMoved?.[c.uid] && S.channels.get(S.layout.dupMoved[c.uid]);
  const rs = reviewReasons(c);
  return `<b>${esc(c.number)} ${esc(c.name)}</b>
    ${c.m3uDesc ? `<div style="margin:3px 0 5px;color:#c9cfdb;display:-webkit-box;-webkit-line-clamp:4;-webkit-box-orient:vertical;overflow:hidden">${esc(c.m3uDesc)}</div>` : ""}
    ${row("Source", `<span style="display:inline-block;width:8px;height:8px;border-radius:50%;background:${srcColor(c.deviceId)}"></span> ${esc(c.source)}`)}
    ${row("Placed by", esc(c.why))}
    ${row("M3U group", esc(c.m3uGroup))}${row("Genres", esc(c.m3uGenres))}
    ${c.guide ? row("Guide (24h)", esc(c.guideSummary || "") + (c.guideType ? ` → ${esc(c.guideType.type)}` : "")) : ""}
    ${row("Gracenote ID", esc(c.raw?.Station))}${row("Affiliate", esc(affiliateOf(c)))}

    ${c.stackN ? (() => { const rep0 = c.stackOf ? S.channels.get(c.stackOf) : c, all = [rep0, ...[...S.channels.values()].filter(x => x.stackOf === rep0.uid)];
      return `<div style="margin-top:4px"><span class="k">Stacked: Channels shows these ${all.length} copies as one guide entry (by ${stackMode() === "guide" ? "guide data" : "channel number"}):</span>`
        + all.map(x => `<div style="margin-left:8px">${x === c ? "▸ " : "· "}<span style="display:inline-block;width:8px;height:8px;border-radius:50%;background:${srcColor(x.deviceId)}"></span> ${esc(x.source)} · ${esc(x.number)} ${esc(x.name)} <span class="k">(priority #${(S.priority.get(x.deviceId) ?? 0) + 1}${x === rep0 ? ", main copy" : ""})</span></div>`).join("") + `</div>`; })() : ""}
    ${c.dup ? row("Also on", esc(c.dupOf) + ` <span class='k'>(${{ strong: "same Gracenote ID", good: "same guide ID", weak: "name match only" }[dupEvidence(S.dupSetOf.get(c.uid) || []).strength]}; click dup to compare)</span>`) : ""}
    ${moved ? row("Excluded", `duplicate of ${esc(moved.source)}'s copy`) : ""}
    ${c.missing ? row("Missing", esc(c.reason) + " <span class='k'>(still saved)</span>") : ""}
    ${c.hidden ? row("Hidden", "on the DVR") : ""}
    ${rs.length ? `<div class="rv">Needs review: ${esc(rs.join(", "))}</div>` : ""}`;
}
let hoverTimer = null, hoverUid = null;
function hideCard() { clearTimeout(hoverTimer); hoverUid = null; $("#hovercard").style.display = "none"; }
function placeCard(x, y) {
  const el = $("#hovercard"), w = el.offsetWidth, h = el.offsetHeight;
  let left = x + 14, top = y + 16;
  if (left + w > innerWidth - 8) left = x - w - 14;
  if (top + h > innerHeight - 8) top = y - h - 12;
  el.style.left = Math.max(8, left) + "px"; el.style.top = Math.max(8, top) + "px";
}
$("#board").addEventListener("mousemove", e => {
  const row = e.target.closest(".ch");
  if (!row || e.target.closest(".dupbtn,.ord") || S.dragUids) { if (hoverUid) hideCard(); return; }
  if (row.dataset.uid !== hoverUid) {
    hideCard(); hoverUid = row.dataset.uid; const x = e.clientX, y = e.clientY;
    hoverTimer = setTimeout(() => { const c = S.channels.get(hoverUid); if (!c || $("#menu").classList.contains("show") || $("#modalBg").classList.contains("show")) return; const el = $("#hovercard"); el.innerHTML = cardHTML(c); el.style.display = "block"; placeCard(x, y); }, 550);
  } else if ($("#hovercard").style.display === "block") placeCard(e.clientX, e.clientY);
});
for (const ev of ["mouseleave", "mousedown", "dragstart", "wheel"]) $("#board").addEventListener(ev, hideCard);
$("#board").addEventListener("scroll", () => { hideCard(); if (S.selected.size) placeSelbar(); }, true); // list scrolls don't bubble
addEventListener("resize", () => { if (S.selected.size) placeSelbar(); });
function colHTML(gid, name, color, special, sub) {
  const all = S.layout.members[gid] || [];
  const vis = all.map(u => S.channels.get(u)).filter(visible);
  const g = S.layout.groups.find(g => g.id === gid);
  const collapsed = g?.collapsed && !S.filter;
  if (collapsed) return `<section class="col collapsed" data-gid="${gid}">
    <div class="col-head" draggable="true" data-gid="${gid}"><span class="swatch" style="background:${color}"></span><span class="name" data-gid="${gid}">${esc(name)}</span>
      <span class="count">${all.length}</span><button class="ghost colmenu" data-gid="${gid}" title="Group options">⋯</button></div>
    ${sub ? `<div class="col-sub">${sub}</div>` : ""}
    <div class="list" data-gid="${gid}"><div class="collapsed-note">${vis.length} channels hidden<br><br><button class="expand" data-gid="${gid}">Show</button></div></div></section>`;
  return `<section class="col${special ? " special" : ""}" data-gid="${gid}">
    <div class="col-head" ${special ? "" : `draggable="true"`} data-gid="${gid}">
      <span class="swatch" style="background:${color}"></span><span class="name" data-gid="${gid}">${esc(name)}</span>
      <span class="count">${vis.length === all.length ? all.length : `${vis.length}/${all.length}`}</span>
      <button class="ghost colmenu" data-gid="${gid}" title="Group options">⋯</button>
    </div>${sub ? `<div class="col-sub">${sub}</div>` : ""}
    <div class="list${vis.length ? "" : " empty"}" data-gid="${gid}">${vis.map(chHTML).join("")}</div></section>`;
}
function render() {
  if (S.layout && S.analysisKey !== analysisInputs()) refreshAnalysis().then(render).catch(e => console.warn("analyze", e));
  markDuplicates();
  const b = $("#board"); const scroll = [...b.querySelectorAll(".list")].map(l => [l.dataset.gid, l.scrollTop]); const bx = b.scrollLeft;
  const fileable = (S.layout.members[UNSORTED] || []).filter(u => { const c = S.channels.get(u); return c && !c.hidden && !c.missing && !srcOff(c) && !isDyn(c); }).length;
  const inbox = (fileable ? `<button class="primary" data-act="autofile" style="width:100%;margin:2px 0 6px">Auto-file ${fileable} Channel${fileable === 1 ? "" : "s"}</button>` : "")
    + ($("#includeUnsorted").checked ? "Saved at the end of the collection" : "Not saved (Settings)");
  let h = colHTML(UNSORTED, "Unsorted", "#8b93a5", true, inbox);
  for (const g of S.layout.groups) h += colHTML(g.id, g.name, g.color, false, dynamicGroupInfo(g.id));
  h += `<section class="col addcol special" data-act="addgroup" title="Add a group at the end (or use a column's ⋯ → Add group after this)"><div style="font-size:22px">+</div><div>Add Group</div></section>`;
  h += colHTML(EXCLUDED, "Excluded", "#ef5b5b", true, "Never saved to the collection");
  b.classList.toggle("compact", !!S.layout.compact); $("#compactCols").checked = !!S.layout.compact;
  const js = $("#jumpSel"); js.innerHTML = `<option value="">Jump to Group…</option>` + S.layout.groups.map(g => `<option value="${g.id}">${esc(g.name)} (${(S.layout.members[g.id] || []).length})</option>`).join("");
  b.innerHTML = h; b.scrollLeft = bx;
  for (const [gid, st] of scroll) { const l = b.querySelector(`.list[data-gid="${gid}"]`); if (l) l.scrollTop = st; }
  renderFilters();
  // selection bar
  const n = S.selected.size;
  $("#selbar").classList.toggle("show", n > 0);
  if (n) requestAnimationFrame(placeSelbar);
  $("#selCount").textContent = `${n} selected`;
  $("#forgetSel").style.display = [...S.selected].some(u => S.channels.get(u)?.missing) ? "" : "none";
  if (n) { const pv = autoFilePreview([...S.selected]); $("#autoSel").textContent = n === 1 && pv ? `Auto-file ${pv}` : "Auto-file"; $("#autoSel").title = pv ? `Auto-file: ${pv}` : "File the selected channels into their best-matching groups"; }

  $("#reviewSel").style.display = [...S.selected].some(u => needsReview(S.channels.get(u))) ? "" : "none";
  $("#moveTo").innerHTML = [...S.layout.groups.map(g => [g.id, g.name]), [UNSORTED, "Unsorted"], [EXCLUDED, "Excluded"]].map(([id, nm]) => `<option value="${id}">${esc(nm)}</option>`).join("");
  updateSaveBtn();
  if ($("#drawer").classList.contains("show")) renderPreview();
}
const SRC_COLORS = ["#4f8cff","#3ecf8e","#f5a524","#b67cff","#2fc6d6","#ff7ab6","#a3d35a","#ff9156","#8f9bb3","#e3c65b","#5ad1a3","#ef5b5b"];
const srcLabel = id => S.layout?.srcLabels?.[id] || autoSrcLabel(id);
function autoSrcLabel(id) {
  const d = S.devices.find(d => d.DeviceID === id); let n = String(d?.FriendlyName || id);
  if (/hdhomerun/i.test(n)) { const model = n.replace(/hdhomerun/i, "").trim(); return model ? `HDHR ${model}`.slice(0, 16) : "HDHomeRun"; }
  n = n.replace(/^FastChannels\s*(Feed\s*)?/i, "FC ").replace(/PrismCast/gi, " PC").replace(/([a-z])([A-Z])/g, "$1 $2").replace(/\s+/g, " ").trim();
  return n.length > 16 ? n.slice(0, 15) + "…" : n;
}
function srcColor(id) { const i = S.devices.findIndex(d => d.DeviceID === id); return i < 0 ? "#555" : SRC_COLORS[i % SRC_COLORS.length]; }
function placeSelbar() {
  const bar = $("#selbar"), row = S.lastClicked && document.querySelector(`.ch[data-uid="${CSS.escape(S.lastClicked)}"]`);
  if (!row) { bar.style.left = "50%"; bar.style.top = ""; bar.style.bottom = "18px"; bar.style.transform = "translateX(-50%)"; return; }
  const r = row.getBoundingClientRect(), h = bar.offsetHeight, w = bar.offsetWidth;
  let top = r.bottom + 6; if (top + h > innerHeight - 8) top = r.top - h - 6;
  bar.style.transform = "none"; bar.style.bottom = "auto";
  bar.style.top = Math.max(8, top) + "px"; bar.style.left = Math.max(8, Math.min(r.left, innerWidth - w - 8)) + "px";
}
function renderChips() {
  const el = $("#sourceChips");
  const sel = [...S.sources], dot = id => `<i style="display:inline-block;width:9px;height:9px;border-radius:50%;background:${srcColor(id)};margin-right:7px"></i>`;
  const label = !sel.length ? "All Sources" : sel.length === 1 ? dot(sel[0]) + esc(srcLabel(sel[0])) + " Only" : `${sel.length} Sources`;
  el.innerHTML = `<button id="srcPick" class="${sel.length ? "filtering" : ""}" title="View filter: show only some sources' channels on the board (doesn't change what's saved)"><span class="k">Show:</span> ${label} ▾</button>`;
  const open = anchor => openMenu([
    { label: "All Sources", html: `<span class="k" style="font-size:11px">VIEW FILTER · doesn't change what's saved · pick one or more</span><br><span class="sw ${S.sources.size ? "" : "on"}"></span><b>All Sources</b>`, run: () => { S.sources = new Set(); renderChips(); render(); } },
    ...S.devices.map(d => { const off = S.layout?.excludedSources?.includes(d.DeviceID), dyn = S.layout?.dynamicSources?.[d.DeviceID], on = S.sources.has(d.DeviceID);
      return { label: d.FriendlyName || d.DeviceID, html: `<span class="sw ${on ? "on" : ""}"></span>${dot(d.DeviceID)}${esc(d.FriendlyName || d.DeviceID)}${off ? ' <span class="k">(excluded)</span>' : dyn ? ' <span class="k">(dynamic)</span>' : ""}`,
        run: () => { on ? S.sources.delete(d.DeviceID) : S.sources.add(d.DeviceID); renderChips(); render(); setTimeout(() => open($("#srcPick")), 0); } }; }),
  ], anchor);
  $("#srcPick").onclick = e => { e.stopPropagation(); open(e.currentTarget); };
}
async function renderPreview() {
  const plan = await savePlan(); const main = plan[0];
  let i = 0, h = `<p style="color:var(--dim);margin:6px 0">${main.items.length} channels will be written to <b>${esc(S.coll ? collName(S.coll) : "—")}</b>.</p>`;
  for (const p of plan.slice(1))
    h += `<p style="color:var(--dim);margin:10px 0 0">${saveToOf(p.group) === "both" ? "Also" : "+"} ${p.items.length} in the separate collection <b>${esc(p.name)}</b></p>`;
  for (const s of S.planSections) {
    const rows = s.uids.map(u => S.channels.get(u)).filter(Boolean); if (!rows.length) continue;
    const g = S.layout.groups.find(g => g.id === s.gid);
    h += `<div class="pv-group">${esc(g ? g.name : "Unsorted")}</div>` + rows.map(c => `<div class="pv-row"><span class="i">${++i}</span><span>${esc(c.number)} ${esc(c.name)}</span></div>`).join("");
  }
  $("#preview").innerHTML = h;
}

/* ---------- Interaction: selection ---------- */
$("#board").addEventListener("click", e => {
  const cm = e.target.closest(".colmenu"); if (cm) { e.stopPropagation(); return openColMenu(cm.dataset.gid, cm); }
  const db = e.target.closest(".dupbtn"); if (db) { e.stopPropagation(); return openDupMenu(db.dataset.uid, db); }
  const act = e.target.closest("[data-act]");
  if (act) { e.stopPropagation();
    if (act.dataset.act === "autofile") return autoGroup(false);
    if (act.dataset.act === "addgroup") return addGroupDialog(S.layout.groups.at(-1)?.id); }
  const ex = e.target.closest(".expand"); if (ex) { const g = S.layout.groups.find(g => g.id === ex.dataset.gid); if (g) { g.collapsed = false; persistLayout(); render(); } return; }
  if (e.target.closest(".ord")) return;
  const ch = e.target.closest(".ch"); if (!ch) { if (!e.target.closest(".col-head")) clearSel(); return; }
  const uid = ch.dataset.uid;
  if (e.shiftKey && S.lastClicked) {
    const list = [...ch.parentElement.querySelectorAll(".ch")].map(x => x.dataset.uid);
    const a = list.indexOf(S.lastClicked), b = list.indexOf(uid);
    if (a >= 0) { list.slice(Math.min(a, b), Math.max(a, b) + 1).forEach(u => S.selected.add(u)); render(); return; }
  }
  if (e.metaKey || e.ctrlKey) { S.selected.has(uid) ? S.selected.delete(uid) : S.selected.add(uid); }
  else S.selected = (S.selected.size === 1 && S.selected.has(uid)) ? new Set() : new Set([uid]);
  S.lastClicked = uid; render();
});
$("#board").addEventListener("contextmenu", e => {
  const row = e.target.closest(".ch"); if (!row || S.numberMode) return;
  e.preventDefault(); hideCard();
  const uid = row.dataset.uid;
  if (!S.selected.has(uid)) { S.selected = new Set([uid]); S.lastClicked = uid; render(); }
  const sel = [...S.selected].map(u => S.channels.get(u)).filter(Boolean), one = sel.length === 1 ? sel[0] : null;
  const at = { getBoundingClientRect: () => ({ left: e.clientX, top: e.clientY, bottom: e.clientY }) };
  const groups = [...S.layout.groups.map(g => [g.id, g.name]), [UNSORTED, "Unsorted"], [EXCLUDED, "Excluded"]];
  const items = [
    { label: `Move ${one ? "" : sel.length + " "}to…`, run: () => { openMenu(groups.map(([id, nm]) => ({ label: nm, run: () => { moveUids([...S.selected], id); S.selected.clear(); touch(); } })), at); } },
    { label: `Auto-file ${autoFilePreview([...S.selected])}`, run: () => $("#autoSel").click() },
    { label: "Move to top of group", run: () => moveSelEdge(true) },
    { label: "Move to bottom of group", run: () => moveSelEdge(false) },
    "-",
  ];

  if (sel.some(needsReview)) items.push({ label: "Mark reviewed", run: () => $("#reviewSel").click() });
  if (one?.dup) items.push({ label: "Choose duplicate copy…", run: () => openDupMenu(one.uid, at) });
  if (sel.some(c => c.missing)) items.push({ label: "Remove missing", run: () => $("#forgetSel").click() });
  render(); // make the bar buttons reflect the selection
  openMenu(items, at);
});
$("#board").addEventListener("dblclick", e => {
  const nm = e.target.closest(".col-head .name"); if (!nm) return;
  const g = S.layout.groups.find(g => g.id === nm.dataset.gid); if (!g) return;
  renameGroup(g);
});
function clearSel() { if (S.selected.size) { S.selected.clear(); render(); } }

/* ---------- Interaction: drag & drop ---------- */
let dropLine = null;
function removeDropLine() { dropLine?.remove(); dropLine = null; document.querySelectorAll(".dragover-col").forEach(x => x.classList.remove("dragover-col")); }
$("#board").addEventListener("dragstart", e => {
  if (S.numberMode && !e.target.closest(".col-head")) { e.preventDefault(); return; }
  const head = e.target.closest(".col-head[draggable]");
  if (head) { S.dragGroup = head.dataset.gid; S.dragUids = null; e.dataTransfer.effectAllowed = "move"; e.dataTransfer.setData("text/plain", "g"); return; }
  const ch = e.target.closest(".ch"); if (!ch) return;
  const uid = ch.dataset.uid;
  if (!S.selected.has(uid)) { S.selected = new Set([uid]); }
  // keep visual order of the selection
  const order = [...document.querySelectorAll(".ch")].map(x => x.dataset.uid);
  S.dragUids = order.filter(u => S.selected.has(u)); S.dragGroup = null;
  e.dataTransfer.effectAllowed = "move"; e.dataTransfer.setData("text/plain", S.dragUids.join(","));
  if (S.dragUids.length > 1) { const g = document.createElement("div"); g.textContent = `${S.dragUids.length} channels`; g.style.cssText = "position:absolute;top:-99px;padding:6px 10px;background:#4f8cff;color:#fff;border-radius:8px;font:600 13px system-ui"; document.body.appendChild(g); e.dataTransfer.setDragImage(g, 10, 10); setTimeout(() => g.remove()); }
  requestAnimationFrame(() => document.querySelectorAll(".ch").forEach(x => S.selected.has(x.dataset.uid) && x.classList.add("dragging")));
});
$("#board").addEventListener("dragover", e => {
  if (S.dragGroup) {
    const col = e.target.closest(".col"); if (!col || col.classList.contains("special")) return;
    e.preventDefault(); removeDropLine(); col.classList.add("dragover-col"); return;
  }
  if (!S.dragUids) return;
  const list = e.target.closest(".list") || e.target.closest(".col")?.querySelector(".list"); if (!list) return;
  e.preventDefault();
  const rows = [...list.querySelectorAll(".ch:not(.dragging)")];
  let before = null;
  for (const r of rows) { const bb = r.getBoundingClientRect(); if (e.clientY < bb.top + bb.height / 2) { before = r; break; } }
  if (!dropLine) { dropLine = document.createElement("div"); dropLine.className = "drop-line"; }
  before ? list.insertBefore(dropLine, before) : list.appendChild(dropLine);
  dropLine.dataset.before = before ? before.dataset.uid : "";
  dropLine.dataset.gid = list.dataset.gid;
  // auto-scroll list
  const lb = list.getBoundingClientRect();
  if (e.clientY < lb.top + 30) list.scrollTop -= 12; else if (e.clientY > lb.bottom - 30) list.scrollTop += 12;
});
$("#board").addEventListener("drop", e => {
  e.preventDefault();
  if (S.dragGroup) {
    const col = e.target.closest(".col");
    if (col && !col.classList.contains("special") && col.dataset.gid !== S.dragGroup) {
      const gs = S.layout.groups, from = gs.findIndex(g => g.id === S.dragGroup), to = gs.findIndex(g => g.id === col.dataset.gid);
      const [g] = gs.splice(from, 1); gs.splice(to, 0, g); touch();
    }
  } else if (S.dragUids && dropLine) {
    moveUids(S.dragUids, dropLine.dataset.gid, dropLine.dataset.before || null); S.selected.clear(); touch();
  }
  endDrag();
});
$("#board").addEventListener("dragend", endDrag);
function endDrag() { removeDropLine(); S.dragUids = null; S.dragGroup = null; document.querySelectorAll(".dragging").forEach(x => x.classList.remove("dragging")); }

/* ---------- Menus & modals ---------- */
function openMenu(items, anchor) {
  const m = $("#menu");
  m.innerHTML = items.map((it, i) => it === "-" ? "<hr>" : `<button data-i="${i}" class="${it.danger ? "danger" : ""}">${it.html ?? esc(it.label)}</button>`).join("");
  const r = anchor.getBoundingClientRect(); m.classList.add("show"); hideCard();
  const top = r.top ?? r.bottom, h = m.offsetHeight, w = m.offsetWidth;
  let y = r.bottom + 4;
  if (y + h > innerHeight - 8) y = Math.max(8, Math.min(top - h - 4, innerHeight - h - 8)); // flip up / clamp
  m.style.left = Math.max(8, Math.min(r.left, innerWidth - w - 8)) + "px"; m.style.top = y + "px";
  m.onclick = e => { const b = e.target.closest("button"); if (!b) return; closeMenu(); const it = items[+b.dataset.i]; setTimeout(() => it.run(), 0); }; // after this click finishes, so a submenu stays open
}
function closeMenu() { $("#menu").classList.remove("show"); }
document.addEventListener("click", e => { if (!e.target.closest("#menu") && !e.target.closest(".colmenu") && !e.target.closest("#moreBtn") && !e.target.closest(".dupbtn") && !e.target.closest("#srcPick")) closeMenu(); });

function openColMenu(gid, anchor) {
  const g = S.layout.groups.find(g => g.id === gid);
  const items = [
    ...SORTS.map(([k, label]) => ({ label: "Sort: " + label, run: () => sortGroups([gid], k).then(afterSort) })),
    { label: "Renumber rows 10, 20, 30…", run: () => { renumber(gid, true); persistLayout(); render(); } },
    { label: "Remove missing channels in this group", run: () => { const n = forgetMissing([...(S.layout.members[gid] || [])]); toast(n ? `Removed ${n} missing channel${n === 1 ? "" : "s"}` : "No missing channels here", "ok"); if (n) touch(); } },
    { label: "Select all in group", run: () => { (S.layout.members[gid] || []).filter(u => visible(S.channels.get(u))).forEach(u => S.selected.add(u)); render(); } },
  ];
  if (g) {
    const i = S.layout.groups.indexOf(g);
    items.push("-",
      { label: `${saveToOf(g) === "main" ? "✓ " : "    "}Save in ${mainName()} only`, run: () => setSaveTo(g, "main") },
      { label: `${saveToOf(g) === "own" ? "✓ " : "    "}Save to a separate collection only`, run: () => setSaveTo(g, "own") },
      { label: `${saveToOf(g) === "both" ? "✓ " : "    "}Save to both`, run: () => setSaveTo(g, "both") },
      ...(g.collState === "deleted" ? [
        { label: `Recreate “${g.collName}” on next save`, run: () => { delete g.collState; delete g.collSlug; touch(); } },
        { label: "Stop saving it separately", run: () => { delete g.collState; delete g.collSlug; g.saveTo = "main"; touch(); } }] : []),
      "-",
      { label: g.collapsed ? "Expand" : "Collapse", run: () => { g.collapsed = !g.collapsed; persistLayout(); render(); } },
      { label: "Rules…", run: () => rulesDialog(g) },
      { label: "Re-file this group…", run: () => refileGroup(g) },
      { label: "Add group after this…", run: () => addGroupDialog(g.id) },
      { label: "Rename…", run: () => renameGroup(g) },
      { label: "Change colour", run: () => { g.color = PALETTE[(PALETTE.indexOf(g.color) + 1) % PALETTE.length]; touch(); } },
      { label: "Move left", run: () => { if (i > 0) { S.layout.groups.splice(i - 1, 0, ...S.layout.groups.splice(i, 1)); touch(); } } },
      { label: "Move right", run: () => { if (i < S.layout.groups.length - 1) { S.layout.groups.splice(i + 1, 0, ...S.layout.groups.splice(i, 1)); touch(); } } },
      "-",
      { label: "Delete group (channels → Unsorted)", danger: true, run: () => { moveUids(S.layout.members[gid] || [], UNSORTED); delete S.layout.members[gid]; S.layout.groups.splice(i, 1); touch(); } });
  } else if (gid === UNSORTED) {
    items.push("-", { label: "Move all hidden channels → Excluded", run: () => { moveUids((S.layout.members[UNSORTED] || []).filter(u => S.channels.get(u).hidden), EXCLUDED); touch(); } });
  } else if (gid === EXCLUDED) {
    items.push("-", { label: "Move all back to Unsorted", run: () => { moveUids([...(S.layout.members[EXCLUDED] || [])], UNSORTED); touch(); sortGroups([UNSORTED], "number").then(render); } });
  }
  openMenu(items, anchor);
}
function modal(html, onOk, wide = false) {
  $("#modal").onclick = null; $("#modal").onchange = null; // handlers from a previous dialog must not leak into this one
  $("#modal").innerHTML = html; $("#modal").classList.toggle("wide", wide); $("#modalBg").classList.add("show");
  const inp = $("#modal input[type=text]"); inp?.focus(); inp?.select();
  const done = ok => { $("#modalBg").classList.remove("show"); if (ok) onOk(inp ? inp.value.trim() : true); };
  $("#modal").querySelector("[data-ok]").onclick = () => done(true);
  $("#modal").querySelector("[data-cancel]").onclick = () => done(false);
  $("#modal").onkeydown = e => { if (e.key === "Enter" && !e.target.matches("select,[type=search]")) done(true); if (e.key === "Escape") done(false); };
}
function prompt2(title, desc, value, okLabel, cb) {
  modal(`<h3>${esc(title)}</h3>${desc ? `<p>${desc}</p>` : ""}<input type="text" value="${esc(value)}"><div class="row"><button data-cancel>Cancel</button><button class="primary" data-ok>${esc(okLabel)}</button></div>`, v => (v || title === "Category playlist") && cb(v));
}
function confirm2(title, desc, okLabel, cb) {
  modal(`<h3>${esc(title)}</h3><p>${desc}</p><div class="row"><button data-cancel>Cancel</button><button class="primary" data-ok>${esc(okLabel)}</button></div>`, cb);
}
function renameGroup(g) {
  prompt2("Rename group", g.collSlug ? `Its separate collection “${esc(g.collName)}” keeps its name; rename it in Channels if you want them to match.` : "", g.name, "Rename", v => { g.name = v; touch(); });
}

// Status line: load-time information lives here instead of in pop-up messages
S.notes = [];
function note(text, level = "") { if (text) { S.notes.push({ text, level }); renderNotes(); } }
function clearNotes() { S.notes = []; renderNotes(); }
function renderNotes() {
  const el = $("#notes"); if (!el) return;
  el.innerHTML = S.notes.filter(n => !n.m3u).map(n => `<span class="note ${n.level}">${n.level === "bad" ? "⚠ " : n.level === "warn" ? "• " : ""}${esc(n.text)}</span>`).join("");
  const w = S.notes.some(n => n.level === "warn" || n.level === "bad");
  $("#dataWarn").style.display = w ? "" : "none";
  $("#dataBtn").title = w ? "Something needs attention: click for details" : "What was loaded from your DVR";
}
let toastTimer;
function toast(msg, kind = "") { const t = $("#toast"); t.textContent = msg; t.className = `toast show ${kind}`; clearTimeout(toastTimer); toastTimer = setTimeout(() => t.className = "toast", kind === "err" ? 7000 : 3500); }

/* ---------- Toolbar wiring ---------- */
$("#search").addEventListener("input", e => { S.filter = e.target.value.trim().toLowerCase(); render(); });
$("#sourcesBtn").addEventListener("click", () => {
  const ex = new Set(S.layout.excludedSources || []);
  const count = id => [...S.channels.values()].filter(c => c.deviceId === id && !c.missing).length;
  const dyn = S.layout.dynamicSources || {};
  const groupOpts = cur => S.layout.groups.map(g => `<option value="${g.id}" ${g.id === cur ? "selected" : ""}>${esc(g.name)}</option>`).join("") + `<option value="__new" ${cur ? "" : "selected"}>New group…</option>`;
  const sortOpts = cur => SORTS.filter(([k]) => !["mine", "reverse", "favorite", "hd"].includes(k)).map(([k, l]) => `<option value="${k}" ${k === (cur || "number") ? "selected" : ""}>${esc(l)}</option>`).join("");
  const rows = S.devices.map(d => { const id = d.DeviceID, mode = ex.has(id) ? "exclude" : dyn[id] ? "dynamic" : "include";
    return `<div class="srcrow" data-dev="${esc(id)}" data-q="${esc((d.FriendlyName || "") + " " + id).toLowerCase()}">
      <div class="who"><b><i style="display:inline-block;width:9px;height:9px;border-radius:50%;background:${srcColor(id)};margin-right:6px"></i>${esc(d.FriendlyName || id)}</b><span class="sub">${esc(id)} · ${count(id)} channels · priority #${(S.priority.get(id) ?? 0) + 1} · label <input type="text" class="slabel" value="${esc(srcLabel(id))}" style="width:120px;padding:1px 6px;font-size:12px" title="Short name shown on each channel"></span></div>
      <select class="mode"><option value="include" ${mode === "include" ? "selected" : ""}>Include</option><option value="dynamic" ${mode === "dynamic" ? "selected" : ""}>Include as dynamic</option><option value="exclude" ${mode === "exclude" ? "selected" : ""}>Exclude</option></select>
      <div class="dynopts" style="${mode === "dynamic" ? "" : "display:none"}">
        into <select class="dgroup">${groupOpts(dyn[id]?.group)}</select> sorted by <select class="dsort">${sortOpts(dyn[id]?.sort)}</select>
      </div></div>`; }).join("");
  modal(`<h3>Sources in Your Collections${helpLink("sources")}</h3>
    <p><b>Include</b>: normal. <b>Include as dynamic</b>: for channels that come and go (live events). They always go to one group, sorted automatically, with no NEW badges, and are dropped quietly when they end. A new dynamic group is saved to its own separate collection (change that in the group's ⋯ menu). <b>Exclude</b>: left out entirely (positions kept).</p>
    ${S.devices.length > 8 ? `<input type="search" class="srcfilter" placeholder="Filter ${S.devices.length} sources…">` : ""}
    <div class="scroll">${rows}</div>
    <details style="margin-top:10px"><summary class="k" style="cursor:pointer">Advanced: more places to get categories</summary>
      <div class="k" style="margin:8px 0 4px">Normally not needed: the sorter reads your M3U sources' playlists automatically (see the status panel at the top left).</div>
      <div class="dp-row"><button type="button" id="srcImport">Read a playlist file…</button> <span class="k">If a source's playlist couldn't be read automatically, choose the .m3u file and its categories are used for that source's channels.</span></div>
      <div class="dp-row"><button type="button" id="srcRef">${S.layout.refM3U ? "Change borrowed playlist…" : "Borrow categories from a playlist URL…"}</button> <span class="k">Use another playlist's categories for channels on <i>any</i> source, matched by Gracenote ID (e.g. a FastChannels feed to categorize your YouTube TV channels).${S.layout.refM3U ? ` Now using: <code>${esc(S.layout.refM3U)}</code>` : ""}</span></div>
    </details>
    <div class="row"><button data-cancel>Cancel</button><button class="primary" data-ok>Apply</button></div>`, () => {
    const off = [], nd = {};
    for (const row of $("#modal").querySelectorAll(".srcrow")) {
      const id = row.dataset.dev, mode = row.querySelector(".mode").value;
      if (mode === "exclude") off.push(id);
      if (mode === "dynamic") {
        let gid = row.querySelector(".dgroup").value;
        let fresh = false;
        if (gid === "__new") { const before = S.layout.groups.length; gid = groupNamed(devName(id)).id; fresh = S.layout.groups.length > before; }
        const prev = dyn[id] || {};
        nd[id] = { group: gid, sort: row.querySelector(".dsort").value };
        const g = S.layout.groups.find(g => g.id === gid);
        if (g && (fresh || !prev.group)) { g.collapsed = true; if (!g.saveTo) g.saveTo = "own"; } // events: separate collection by default
      }
    }
    S.layout.excludedSources = off; S.layout.dynamicSources = nd;
    S.layout.srcLabels = {};
    for (const row of $("#modal").querySelectorAll(".srcrow")) { const v = row.querySelector(".slabel")?.value.trim(); const id = row.dataset.dev;
      if (v && v !== autoSrcLabel(id)) S.layout.srcLabels[id] = v; }
    S.sources = new Set([...S.sources].filter(d => !off.includes(d)));
    S.layout.pendingNew = (S.layout.pendingNew || []).filter(u => !nd[u.slice(0, u.indexOf("|"))]);
    renderChips(); reapplyLayout();
    const parts = [];
    if (Object.keys(nd).length) parts.push(`dynamic: ${fmtList(Object.keys(nd).map(devName))}`);
    if (off.length) parts.push(`excluded: ${fmtList(off.map(devName))}`);
    toast(parts.length ? "Sources updated — " + parts.join("; ") : "All sources included normally", "ok");
  }, true);
  $("#srcImport").onclick = () => { $("#modalBg").classList.remove("show"); $("#m3uIn").click(); };
  $("#srcRef").onclick = () => { $("#modalBg").classList.remove("show"); tool(S.layout.refM3U ? "Change category playlist" : "Use a category playlist").run(); };
  $("#modal .srcfilter")?.addEventListener("input", e => { const q = e.target.value.trim().toLowerCase();
    for (const r of $("#modal").querySelectorAll(".srcrow")) r.style.display = !q || r.dataset.q.includes(q) ? "" : "none"; });
  $("#modal").addEventListener("change", e => { const m = e.target.closest(".mode"); if (m) m.closest(".srcrow").querySelector(".dynopts").style.display = m.value === "dynamic" ? "" : "none"; });
});
// ----- filters: what you see, never what's saved
function statusCounts() { const n = {}; for (const [k] of STATUSES) n[k] = 0; for (const c of S.channels.values()) { if (srcOff(c)) continue; for (const [k] of STATUSES) if (statusMatch(c, k)) n[k]++; } return n; }
function renderFilters() {
  const n = statusCounts();
  for (const k of [...S.statuses]) if (!n[k] && k !== "stacked" && k !== "dupall") S.statuses.delete(k); // nothing left to review
  const on = STATUSES.filter(x => S.statuses.has(x[0]));
  const b = $("#statusPick"); b.classList.toggle("filtering", on.length > 0);
  b.innerHTML = on.length ? `<span class="k">Status:</span> ${esc(on.length > 2 ? `${on.length} filters` : on.map(x => x[1]).join(" + "))} ▾` : `<span class="k">Status:</span> All${n.review ? ` <span class="cnt">· ${n.review} Need Review</span>` : ""} ▾`;
  const active = S.statuses.size || S.sources.size || S.filter;
  $("#clearFilters").style.display = active ? "" : "none";
  const fb = $("#filterBar"); fb.style.display = active ? "" : "none";
  if (active) {
    const all = [...S.channels.values()].filter(c => !srcOff(c)), shown = all.filter(visible).length;
    const parts = [S.filter && `“${esc(S.filter)}”`, S.sources.size && `${S.sources.size} source${S.sources.size === 1 ? "" : "s"}`, on.length && esc(on.map(x => x[1].toLowerCase()).join(" or "))].filter(Boolean);
    $("#filterText").innerHTML = `Showing <b>${shown}</b> of ${all.length} channels · ${parts.join(" · ")}`;
    const acts = [];
    if (hasStatus("dup") || (hasStatus("review") && n.dup)) acts.push(`<button data-fa="resolve">Resolve Duplicates…</button>`);
    if (hasStatus("review") || hasStatus("new") || hasStatus("missing")) acts.push(`<button data-fa="reviewed">Mark These Reviewed</button>`);
    if (hasStatus("missing")) acts.push(`<button data-fa="forget">Remove Missing Channels…</button>`);
    $("#filterActions").innerHTML = acts.join("");
  }
}
$("#statusPick").addEventListener("click", e => { e.stopPropagation(); const n = statusCounts();
  const anchor = e.currentTarget;
  const open = () => openMenu([{ label: "All Channels", html: `<span class="k" style="font-size:11px">VIEW FILTER · turn on several to combine · doesn't change what's saved</span><br><span class="sw ${S.statuses.size ? "" : "on"}"></span><b>All Channels</b>`, run: () => { S.statuses.clear(); render(); } },
    ...STATUSES.map(([k, label, hint]) => ({ label, html: `<span class="sw ${S.statuses.has(k) ? "on" : ""}"></span>${esc(label)} <span class="k">(${statusCounts()[k]}) · ${esc(hint)}</span>`,
      run: () => { S.statuses.has(k) ? S.statuses.delete(k) : S.statuses.add(k); render(); setTimeout(open, 0); } }))], anchor);
  open(); });
$("#clearFilters").addEventListener("click", () => { S.statuses.clear(); S.sources = new Set(); S.filter = ""; $("#search").value = ""; renderChips(); render(); });
$("#filterActions").addEventListener("click", e => { const a = e.target.closest("[data-fa]")?.dataset.fa; if (!a) return;
  if (a === "resolve") tool("Resolve duplicates").run();
  if (a === "forget") tool("Remove missing channels").run();
  if (a === "reviewed") { const u = [...S.channels.values()].filter(c => visible(c) && needsReview(c)).map(c => c.uid); markAllReviewed(u); persistLayout(); render(); toast(`Marked ${u.length} reviewed`, "ok"); } });
$("#autoNew").addEventListener("change", e => { S.layout.autoNew = e.target.checked; persistLayout(); });
$("#playlistGroups").addEventListener("change", async e => { S.layout.playlistGroups = e.target.checked; await engineOp("match"); render(); }); // re-read guesses

$("#includeUnsorted").addEventListener("change", e => { S.layout.includeUnsorted = e.target.checked; touch(); });
$("#sourceChips").addEventListener("click", e => { const c = e.target.closest(".chip"); if (!c) return; const d = c.dataset.dev; S.sources.has(d) ? S.sources.delete(d) : S.sources.add(d); renderChips(); render(); });
$("#collSel").addEventListener("change", e => { S.coll = S.collections.find(c => c.slug === e.target.value) || null; S.layout.collection = S.coll?.slug || null; S.layout.collectionName = S.coll ? collName(S.coll) : null; S.dirty = true; engineOp("match").then(render).catch(err => toast(err.message, "err")); });
$("#newColl").addEventListener("click", () => prompt2("New channel collection", "Creates an empty collection on your DVR. Your grouped order is written to it when you click Save.", "All Channels", "Create", n => createCollection(n).catch(e => toast(e.message, "err"))));
$("#saveBtn").addEventListener("click", async () => {
  try { S.collections = await api("/dvr/collections/channels"); } catch {}
  await engineOp("match"); if (S.deletedWarn) { render(); toast(S.deletedWarn, "err"); S.deletedWarn = null; }
  const plan = await savePlan();
  const li = plan.map(p => `<li><b>${esc(p.name)}</b>: ${p.items.length} channels${p.main ? " (your grouped lineup)" : ` (group “${esc(p.group.name)}”)`}${p.create ? " · <i>will be created (then add it in Channels: Settings → Channel Collections)</i>" : ""}${p.adopt ? ` · <span style="color:var(--warn)">already exists in Channels; its channels will be replaced</span>` : ""}${p.edited ? ` · <span style="color:var(--warn)">edited in Channels since your last save; will be overwritten</span>` : ""}</li>`).join("");
  const anyEdited = plan.some(p => p.edited || p.adopt);
  confirm2("Save to Channels DVR", `This replaces the channel list of ${plan.length === 1 ? "this collection" : `these ${plan.length} collections`}:<ul style="margin:8px 0 0;padding-left:18px">${li}</ul>` +
    (anyEdited ? `<p style="color:var(--warn)">The current contents of the marked collection${plan.filter(p => p.edited || p.adopt).length > 1 ? "s" : ""} will be lost.</p>` : ""), anyEdited ? "Overwrite and save" : "Save", () => saveToDVR());
});
$("#previewBtn").addEventListener("click", () => { $("#drawer").classList.toggle("show"); renderPreview(); });
$("#closeDrawer").addEventListener("click", () => $("#drawer").classList.remove("show"));
// ---- Adding and arranging groups
function scrollToGroup(gid) {
  setTimeout(() => { const col = $(`#board .col[data-gid="${gid}"]`); col?.scrollIntoView({ behavior: "smooth", inline: "center", block: "nearest" });
    col?.animate([{ outline: "2px solid var(--accent)" }, { outline: "2px solid transparent" }], { duration: 1400 }); }, 0);
}
function addGroupDialog(afterGid = null) {
  const opts = [`<option value="__start">At the start</option>`, ...S.layout.groups.map(g => `<option value="${g.id}" ${g.id === afterGid ? "selected" : ""}>After “${esc(g.name)}”</option>`)];
  if (!afterGid) opts[opts.length - 1] = opts[opts.length - 1].replace("<option ", "<option selected ");
  modal(`<h3>New Group</h3><input type="text" placeholder="Group name"><p style="margin:12px 0 4px">Position</p><select class="gpos" style="width:100%">${opts.join("")}</select>
    <div class="row"><button data-cancel>Cancel</button><button class="primary" data-ok>Add</button></div>`, name => {
    if (!name) return toast("Give the group a name", "err");
    if (S.layout.groups.some(g => g.name.toLowerCase() === name.toLowerCase())) return toast(`There's already a group called “${name}”`, "err");
    const pos = $("#modal .gpos").value;
    const g = { id: newId(), name, color: PALETTE[S.layout.groups.length % PALETTE.length] };
    const i = pos === "__start" ? 0 : S.layout.groups.findIndex(x => x.id === pos) + 1;
    S.layout.groups.splice(i, 0, g); S.layout.members[g.id] = [];
    touch(); scrollToGroup(g.id);
  });
}
function arrangeGroupsDialog() {
  let order = S.layout.groups.map(g => g.id);
  const byId = Object.fromEntries(S.layout.groups.map(g => [g.id, g]));
  const draw = () => {
    $("#modal .glist").innerHTML = order.map((id, i) => { const g = byId[id];
      return `<div class="srcrow garr" draggable="true" data-id="${id}" style="grid-template-columns:auto 1fr auto;cursor:grab">
        <span class="swatch" style="width:10px;height:10px;border-radius:3px;background:${g.color}"></span>
        <div class="who"><b>${i + 1}. ${esc(g.name)}</b><span class="sub">${(S.layout.members[id] || []).length} channels${saveToOf(g) !== "main" ? ` · ${saveToOf(g) === "own" ? "separate only" : "also separate"}` : ""}</span></div>
        <div style="display:flex;gap:4px"><button class="ghost" data-mv="top" title="Move to top">⇈</button><button class="ghost" data-mv="up" title="Up">↑</button><button class="ghost" data-mv="down" title="Down">↓</button><button class="ghost" data-mv="bottom" title="Move to bottom">⇊</button></div></div>`; }).join("");
  };
  modal(`<h3>Arrange Groups</h3><p>The order here is the order in the collection. Drag rows or use the arrows.</p>
    <div class="scroll glist"></div><div class="row"><button data-cancel>Cancel</button><button class="primary" data-ok>Apply</button></div>`, () => {
    S.layout.groups = order.map(id => byId[id]); touch();
  }, true);
  draw();
  const list = $("#modal .glist");
  list.onclick = e => {
    const b = e.target.closest("[data-mv]"); if (!b) return;
    const id = b.closest(".garr").dataset.id, i = order.indexOf(id); order.splice(i, 1);
    const to = { top: 0, up: Math.max(0, i - 1), down: Math.min(order.length, i + 1), bottom: order.length }[b.dataset.mv];
    order.splice(to, 0, id); draw();
    list.querySelector(`.garr[data-id="${id}"]`)?.scrollIntoView({ block: "nearest" });
  };
  let dragId = null;
  list.ondragstart = e => { dragId = e.target.closest(".garr")?.dataset.id; e.dataTransfer.effectAllowed = "move"; };
  list.ondragover = e => { if (!dragId) return; e.preventDefault(); const r = e.target.closest(".garr"); const me = list.querySelector(`.garr[data-id="${dragId}"]`);
    if (!r || r === me) return; const bb = r.getBoundingClientRect(), after = e.clientY > bb.top + bb.height / 2;
    list.insertBefore(me, after ? r.nextSibling : r); };   // move the row itself; renumber when the drag ends
  const finish = () => { if (!dragId) return; dragId = null; order = [...list.querySelectorAll(".garr")].map(r => r.dataset.id); draw(); };
  list.ondrop = e => { e.preventDefault(); finish(); };
  list.ondragend = finish;
}

$("#arrangeBtn").addEventListener("click", () => arrangeGroupsDialog());
// ---- Proposals: the rules suggest, you confirm. Nothing already placed moves without a preview.
// A suggestion you untick is remembered (layout.declined[uid] = destination) and comes back unticked next time.
const groupLabel = gid => gid === EXCLUDED ? "Excluded" : gid === UNSORTED ? "Unsorted" : (S.layout.groups.find(g => g.id === gid)?.name || "?");
// Suggestions come from the server (Lineup.propose): [{uid, from, key, to, why, do}]
async function proposals(body) {
  const r = await engineOp("propose", body);
  return (r.items || []).map(it => ({ ...it, c: S.channels.get(it.uid) })).filter(it => it.c);
}
function proposalDialog(title, intro, items, doneMsg) {
  if (!items.length) return toast(`${title}: nothing to change. Everything already matches the rules.`, "ok");
  const dec = S.layout.declined || {};
  const rows = items.map((it, i) => { const was = dec[it.c.uid] === it.key;
    return `<label class="srcrow" style="grid-template-columns:auto 1fr;cursor:pointer"><input type="checkbox" data-i="${i}" ${was ? "" : "checked"}>
      <div class="who"><b>${esc(it.c.number)} ${esc(it.c.name)} <span class="k" style="font-weight:400">${esc(it.c.source)}</span></b>
      <span class="sub">${esc(groupLabel(it.from))} → <b style="color:var(--text)">${esc(it.to)}</b> · ${esc(it.why || "")}${was ? ` · <span style="color:var(--warn)">you declined this before</span>` : ""}</span></div></label>`; }).join("");
  const nDec = items.filter(it => dec[it.c.uid] === it.key).length;
  modal(`<h3>${esc(title)}${helpLink(/^Rules/.test(title) ? "rules" : "filing-and-re-filing")}</h3><p>${intro} Switch off anything that should stay where it is.${nDec ? ` ${nDec} suggestion${nDec === 1 ? " you declined before is" : "s you declined before are"} off.` : ""}</p>
    <div class="setbtns" style="margin:0 0 8px"><button type="button" id="pAll">All on</button><button type="button" id="pNone">All off</button><span class="k" id="pCount" style="align-self:center"></span></div>
    <div class="scroll">${rows}</div><div class="row"><button data-cancel>Cancel</button><button class="primary" data-ok>Apply</button></div>`, () => {
    const boxes = [...$("#modal").querySelectorAll("input[data-i]")], strip = ({ c, ...it }) => it;
    const ticked = boxes.filter(b => b.checked).map(b => strip(items[+b.dataset.i])), unticked = boxes.filter(b => !b.checked).map(b => strip(items[+b.dataset.i]));
    engineOp("apply", { ticked, unticked }).then(() => {
      touch(); const kept = unticked.length;
      toast(`${doneMsg(ticked.length)}${kept ? ` · ${kept} left where ${kept === 1 ? "it is" : "they are"}` : ""}.`, "ok");
    }).catch(e => toast(e.message, "err"));
  }, true);
  const count = () => { if (!$("#pCount")) return; const n = [...$("#modal").querySelectorAll("input[data-i]")].filter(b => b.checked).length; $("#pCount").textContent = `${n} of ${items.length} will move`; $("#modal [data-ok]").textContent = `Move ${n}`; };
  $("#pAll").onclick = () => { $("#modal").querySelectorAll("input[data-i]").forEach(b => b.checked = true); count(); };
  $("#pNone").onclick = () => { $("#modal").querySelectorAll("input[data-i]").forEach(b => b.checked = false); count(); };
  $("#modal").onchange = count; count();
}
// ---- Rules… : what sends channels to a group. The built-in categories are just default rules (src/rules.py);
// the server evaluates them. Your own rules are checked first, then the defaults.
const RULE_KIND_LABEL = {
  names: ["Channel name or call sign", "Words in the channel's name or call sign."],
  playlist: ["Playlist group or genre", "The M3U group-title / tvc-guide-genres of channels from playlists."],
  guide: ["Guide category", "Gracenote categories of what the channel airs over the next 24 hours."],
  categories: ["DVR channel category", "Categories the DVR itself lists for the channel."],
  networks: ["Broadcast network (antenna)", "Antenna channels affiliated with these networks, by the DVR's affiliate data or the name."],
  language: ["Guide language", "Channels whose guide is mostly in this language (e.g. es)."],
};
const MODE_LABEL = { word: "whole word", prefix: "word starting with", contains: "contains", exact: "is exactly" };
const COND_FIELDS = [
  ["name", "Name or call sign contains"], ["source", "Source is"], ["playlist", "Playlist group contains"],
  ["guide", "Guide airs at least…"], ["category", "DVR category contains"], ["station", "Gracenote ID is"],
  ["number", "Channel number between"], ["antenna", "Antenna channel"], ["affiliate", "Affiliate contains"], ["hd", "HD"],
];
// Earlier versions of a collection (kept by the server each time the app overwrote it): look, and put one back
async function versionsDialog(slug) {
  const name = collName(S.collections.find(c => c.slug === slug) || { slug });
  const [{ versions }, cur] = await Promise.all([api("/local/engine/versions", { method: "POST", body: JSON.stringify({ slug }) }), api(`/dvr/collections/channels/${encodeURIComponent(slug)}`)]);
  const now = new Set((cur.items || []).map(String));
  const when = t => new Date(t * 1000).toLocaleString([], { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
  const rows = versions.map((v, i) => { const was = new Set(v.items), add = v.items.filter(x => !now.has(x)).length, rem = [...now].filter(x => !was.has(x)).length;
    return `<div class="srcrow" style="display:flex;align-items:center;gap:10px;padding:7px 0;border-bottom:1px solid var(--line)"><span style="flex:1">Before the save of <b>${esc(when(v.at))}</b> · ${v.items.length} channels <span class="k">(${add || rem ? `+${add} −${rem} compared with now` : "same channels as now, maybe a different order"})</span></span><button type="button" data-restore="${i}">Restore</button></div>`; }).join("");
  modal(`<h3>Earlier versions of “${esc(name)}”${helpLink("saving-to-the-dvr")}</h3>
    <p>Each time the app saves over this collection it keeps what was there before (the last ${versions.length ? "few" : "10"}). Restoring puts that list back on the DVR; what's there now is kept as a version too.</p>
    <div class="scroll">${rows || `<p class="k">No earlier versions yet: one is kept the next time the app changes this collection.</p>`}</div>
    <div class="row"><button data-cancel>Close</button><button class="primary" data-ok style="display:none">OK</button></div>`, () => {}, true);
  $("#modal").onclick = async e => {
    const b = e.target.closest("[data-restore]"); if (!b) return;
    const v = versions[+b.dataset.restore];
    try {
      await api("/local/engine/restore", { method: "POST", body: JSON.stringify({ slug, at: v.at }) });
      $("#modalBg").classList.remove("show");
      S.collections = await api("/dvr/collections/channels"); fillCollSel(); render();
      toast(`Restored “${name}” to its ${v.items.length} channels from before ${when(v.at)}. The app now treats it as changed in Channels: Save asks before overwriting it, and automatic updates leave it alone.`, "ok");
    } catch (err) { toast("Restore failed: " + err.message, "err"); }
  };
}
document.addEventListener("click", e => { const a = e.target.closest("[data-versions]"); if (!a) return; e.preventDefault(); versionsDialog(a.dataset.versions); });
function rulesDialog(g) {
  const R = { gid: g.id, rules: structuredClone((S.layout.rules || []).filter(r => r.group === g.id)), antenna: S.layout.antennaGroup === g.id };
  const termHtml = t => { const re = t.length > 2 && t.startsWith("/") && t.endsWith("/");
    return `<span class="term${re ? " re" : ""}" title="${re ? "pattern" : ""}">${esc(re ? t.slice(1, -1) : t)}<button type="button" data-delterm="${esc(t)}" title="Remove">×</button></span>`; };
  const condHtml = (cd, i) => {
    const f = cd.field || "name";
    const fsel = `<select data-cf="${i}">${COND_FIELDS.map(([k, l]) => `<option value="${k}"${k === f ? " selected" : ""}>${esc(l)}</option>`).join("")}</select>`;
    let val;
    if (f === "source") val = `<select data-cv="${i}">${S.devices.map(d => `<option value="${esc(d.DeviceID)}"${d.DeviceID === cd.value ? " selected" : ""}>${esc(d.FriendlyName || d.DeviceID)}</option>`).join("")}</select>`;
    else if (f === "antenna" || f === "hd") val = `<select data-cv="${i}"><option value="yes">yes</option><option value="no"${String(cd.value) === "no" ? " selected" : ""}>no</option></select>`;
    else if (f === "number") val = `<input type="text" class="num" data-cv="${i}" value="${esc(cd.value ?? "")}" placeholder="from"> and <input type="text" class="num" data-cv2="${i}" value="${esc(cd.value2 ?? "")}" placeholder="to">`;
    else if (f === "guide") val = `<input type="text" class="num" data-cv2="${i}" value="${esc(cd.value2 ?? 50)}">% of <input type="text" data-cv="${i}" value="${esc(cd.value ?? "")}" placeholder="category, e.g. Sports">`;
    else val = `<input type="text" data-cv="${i}" value="${esc(cd.value ?? "")}" placeholder="${f === "station" ? "IDs, comma-separated" : "text"}">`;
    return `<div class="cond">${fsel}${val}<button type="button" class="del" data-delcond="${i}" title="Remove condition">×</button></div>`;
  };
  const ruleHtml = (r, ri) => {
    if (r.kind === "custom") return `<div class="rule" data-ri="${ri}"><div class="rhead"><b>Your rule</b>
        <select data-when="${ri}"><option value="all">all of these</option><option value="any"${r.when === "any" ? " selected" : ""}>any of these</option></select>
        <span class="sp"></span><button type="button" class="del" data-delrule="${ri}" title="Delete rule">🗑</button></div>
      ${(r.conds || []).map((cd, i) => condHtml(cd, `${ri}.${i}`)).join("")}
      <button type="button" data-addcond="${ri}">+ Condition</button></div>`;
    const [title, help] = RULE_KIND_LABEL[r.kind] || [r.kind, ""];
    const tag = r.default ? `<span class="tag${r.edited ? " ed" : ""}">${r.edited ? "default, edited" : "default"}</span>` : "";
    const modeSel = `<select data-mode="${ri}">${Object.entries(MODE_LABEL).map(([k, l]) => `<option value="${k}"${k === (r.mode || "word") ? " selected" : ""}>${l}</option>`).join("")}</select>`;
    return `<div class="rule" data-ri="${ri}"><div class="rhead"><b>${esc(title)}</b>${modeSel}${tag}<span class="sp"></span>
        <button type="button" class="del" data-delrule="${ri}" title="Delete rule">🗑</button></div>
      <div class="k" style="margin:-4px 0 6px">${esc(help)}</div>
      <div class="terms">${(r.terms || []).map(termHtml).join("")}<input type="text" data-addterm="${ri}" placeholder="add…  (Enter)"></div>
      ${r.kind === "names" ? `<label class="opt"><input type="checkbox" data-flag="antenna" data-fr="${ri}"${r.antenna === false ? "" : " checked"}>Also use for antenna channels</label>` : ""}
      ${r.kind === "guide" ? `<label class="opt"><input type="checkbox" data-flag="outright" data-fr="${ri}"${r.outright ? " checked" : ""}>Wins outright when it's at least half the day</label>` : ""}
      ${r.newerDefault ? `<div class="k" style="color:var(--warn);margin-top:6px">The default for this rule has changed since you edited it. Restore defaults to take the new one.</div>` : ""}</div>`;
  };
  const body = () => `<div class="k" style="margin-bottom:6px">A channel goes to <b>${esc(g.name)}</b> when one of these rules matches it. Your own rules are checked before the defaults; among groups, the first match wins.</div>
    ${R.rules.map(ruleHtml).join("") || `<p class="k">No rules yet: only channels you move here yourself end up here.</p>`}
    <div class="setbtns" style="margin:10px 0"><button type="button" id="rAddCustom">+ Rule with conditions</button>
      <select id="rAddList"><option value="">+ Word list…</option>${Object.entries(RULE_KIND_LABEL).map(([k, [l]]) => `<option value="${k}">${esc(l)}</option>`).join("")}</select></div>
    <label class="opt" style="display:flex;align-items:center;font-size:13px"><input type="checkbox" id="rAntenna"${R.antenna ? " checked" : ""}>Antenna channels that nothing else matches go here</label>`;
  modal(`<h3>Rules for “${esc(g.name)}”${helpLink("rules")}</h3><div class="scroll" id="rBody" style="padding-top:6px">${body()}</div>
    <div class="row"><span id="rPrev">…</span>${g.defaultType ? `<button type="button" id="rRestore" title="Put back the rules this group started with (your own rules stay)">Restore defaults</button>` : ""}<button data-cancel>Cancel</button><button class="primary" data-ok>Save rules</button></div>`,
    () => saveRules(g, R), true);
  const redraw = () => { const sc = $("#rBody").scrollTop; $("#rBody").innerHTML = body(); $("#rBody").scrollTop = sc; preview(); };
  const at = k => { const [ri, ci] = String(k).split(".").map(Number); return [R.rules[ri], ci]; };
  let pt = null;
  const preview = () => { clearTimeout(pt); pt = setTimeout(async () => {
    try { await flushLayout();
      const r = await api("/local/engine/rules-preview", { method: "POST", body: JSON.stringify({ gid: g.id, rules: R.rules, settings: { antennaGroup: R.antenna ? g.id : (S.layout.antennaGroup === g.id ? null : S.layout.antennaGroup) } }) });
      $("#rPrev") && ($("#rPrev").textContent = `Matches ${r.matches} channel${r.matches === 1 ? "" : "s"}${r.items.length ? ` · ${r.items.length} would move` : " · nothing would move"}`);
      $("#rPrev") && ($("#rPrev").title = r.sample.join(", "));
    } catch (e) { $("#rPrev") && ($("#rPrev").textContent = "Preview failed: " + e.message); } }, 250); };
  const addTerm = inp => { const [r] = at(inp.dataset.addterm), v = inp.value.trim(); if (!v) return;
    r.terms = [...(r.terms || []), ...v.split(/\s*,\s*/).filter(Boolean)]; redraw(); $(`[data-addterm="${inp.dataset.addterm}"]`)?.focus(); };
  $("#modal").addEventListener("keydown", e => { if (e.target.dataset?.addterm != null && e.key === "Enter") { e.preventDefault(); e.stopPropagation(); addTerm(e.target); } }, true);
  $("#modal").onclick = e => {
    const t = e.target;
    if (t.dataset.delterm != null) { const ri = +t.closest(".rule").dataset.ri; R.rules[ri].terms = R.rules[ri].terms.filter(x => x !== t.dataset.delterm); redraw(); }
    else if (t.dataset.delrule != null) { R.rules.splice(+t.dataset.delrule, 1); redraw(); }
    else if (t.dataset.delcond != null) { const [r, ci] = at(t.dataset.delcond); r.conds.splice(ci, 1); redraw(); }
    else if (t.dataset.addcond != null) { R.rules[+t.dataset.addcond].conds.push({ field: "name", value: "" }); redraw(); }
    else if (t.id === "rAddCustom") { R.rules.unshift({ kind: "custom", when: "all", conds: [{ field: "name", value: "" }] }); redraw(); }
    else if (t.id === "rRestore") (async () => {
      const r = await api("/local/engine/rule-defaults", { method: "POST", body: JSON.stringify({ gid: g.id }) });
      R.rules = [...R.rules.filter(x => !x.default), ...r.rules]; redraw(); toast("Default rules restored. Save to keep them.", "ok"); })();
  };
  $("#modal").onchange = e => {
    const t = e.target;
    if (t.dataset.mode != null) R.rules[+t.dataset.mode].mode = t.value;
    else if (t.dataset.when != null) R.rules[+t.dataset.when].when = t.value;
    else if (t.dataset.flag) R.rules[+t.dataset.fr][t.dataset.flag] = t.checked;
    else if (t.dataset.cf != null) { const [r, ci] = at(t.dataset.cf); r.conds[ci] = { field: t.value, value: t.value === "source" ? S.devices[0]?.DeviceID : t.value === "antenna" || t.value === "hd" ? "yes" : "" }; redraw(); return; }
    else if (t.dataset.cv != null) { const [r, ci] = at(t.dataset.cv); r.conds[ci].value = t.value; }
    else if (t.dataset.cv2 != null) { const [r, ci] = at(t.dataset.cv2); r.conds[ci].value2 = t.value; }
    else if (t.id === "rAddList" && t.value) { R.rules.push({ kind: t.value, mode: t.value === "names" ? "word" : t.value === "language" ? "exact" : "contains", terms: [] }); redraw(); return; }
    else if (t.id === "rAntenna") R.antenna = t.checked;
    else if (t.dataset.addterm != null) return addTerm(t);
    preview();
  };
  $("#modal").oninput = e => { const t = e.target; if (t.dataset.cv != null || t.dataset.cv2 != null) { const [r, ci] = at(t.dataset.cv ?? t.dataset.cv2); r.conds[ci][t.dataset.cv != null ? "value" : "value2"] = t.value; preview(); } };
  preview();
}
async function saveRules(g, R) {
  const settings = { antennaGroup: R.antenna ? g.id : (S.layout.antennaGroup === g.id ? null : S.layout.antennaGroup) };
  try {
    const r = await engineOp("rules", { gid: g.id, rules: R.rules, settings });
    S.dirty = true; persistLayout(); render();
    const items = (r.items || []).map(it => ({ ...it, c: S.channels.get(it.uid) })).filter(it => it.c);
    if (!items.length) return toast(`Rules for “${g.name}” saved. No channels need to move.`, "ok");
    proposalDialog(`Rules changed for “${g.name}”`, `${items.length} channel${items.length === 1 ? "" : "s"} would go somewhere else under the new rules.`, items, n => `Moved ${n} channel${n === 1 ? "" : "s"}`);
  } catch (e) { toast("Couldn't save rules: " + e.message, "err"); }
}
async function refileGroup(g) {
  if (guidePromise) await busy("Reading guide data…", guidePromise);
  proposalDialog(`Re-file “${g.name}”`, "These channels match a different group.", await proposals({ uids: [...(S.layout.members[g.id] || [])] }), n => `Moved ${n} out of “${g.name}”`);
}
async function autoGroup(asIs = false) {
  if (guidePromise) await busy("Reading guide data…", guidePromise);
  proposalDialog("Auto-file Unsorted", asIs ? "Using playlist group names as-is, where they exist." : "Where the rules would put each unsorted channel.",
    await proposals({ uids: [...(S.layout.members[UNSORTED] || [])], asIs }), n => `Filed ${n} channel${n === 1 ? "" : "s"}`);
}
async function refileAll() {
  if (guidePromise) await busy("Reading guide data…", guidePromise);
  const uids = [UNSORTED, ...S.layout.groups.map(g => g.id)].flatMap(g => S.layout.members[g] || []);
  proposalDialog("Re-file every channel", "Every channel the current rules would put somewhere else.", await proposals({ uids }), n => `Moved ${n} channel${n === 1 ? "" : "s"}`);
}
async function resolveDupsDialog() {
  const items = await proposals({ dups: true });
  proposalDialog("Resolve duplicates", `For each channel on several sources, keep the copy from the highest-priority source (${esc(S.priorityFrom)}) and exclude the others.`, items, n => `Excluded ${n} duplicate cop${n === 1 ? "y" : "ies"}`);
}

const TOOL_ITEMS = () => [
  { label: "Export layout (.json)", run: () => { const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([JSON.stringify(S.layout, null, 2)], { type: "application/json" })); a.download = "channels-layout.json"; a.click(); } },
  { label: "Import layout (.json)", run: () => $("#fileIn").click() },
  { label: "Auto-group unsorted using M3U group names as-is", run: () => autoGroup(true) },
  { label: "Resolve duplicates by source priority…", run: () => resolveDupsDialog() },
  { label: "Managed collections…", run: async () => {
      const plan = await savePlan();
      const ver = slug => slug ? ` · <a href="#" data-versions="${esc(slug)}">Versions…</a>` : "";
      const rows = [`<li><b>${esc(mainName())}</b>: main lineup, ${plan[0].items.length} channels${plan[0].edited ? ` · <span style="color:var(--warn)">edited in Channels since last save</span>` : ""}${ver(plan[0].slug)}</li>`];
      for (const g of S.layout.groups) {
        if (saveToOf(g) === "main" && !g.collSlug) continue;
        const p = plan.find(p => p.group === g);
        const status = g.collState === "deleted" ? `<span style="color:var(--warn)">deleted in Channels; not being saved</span>`
          : saveToOf(g) === "main" ? "no longer saved separately (collection left on the DVR)"
          : p?.create ? "will be created on next save" : p?.adopt ? "existing collection with this name will be used on next save" : p?.edited ? `<span style="color:var(--warn)">edited in Channels since last save</span>` : "OK";
        rows.push(`<li><b>${esc(g.collName || g.name)}</b>: group “${esc(g.name)}”, ${saveToOf(g) === "both" ? "also in the main lineup" : saveToOf(g) === "own" ? "separate only" : "main only"}, ${(p?.items.length ?? 0)} channels · ${status}${ver(g.collSlug)}</li>`);
      }
      modal(`<h3>Managed Collections${helpLink("saving-to-the-dvr")}</h3><p>Collections this sorter writes when you save. It never deletes a collection; remove one in Channels if you don't want it.</p><div class="scroll"><ul style="padding-left:18px">${rows.join("")}</ul></div><div class="row"><button data-cancel>Close</button><button class="primary" data-ok>OK</button></div>`, () => {}, true);
    } },
  { label: "Re-file every channel…", run: () => refileAll() },
  { label: "Import M3U file (to read its groups)…", run: () => $("#m3uIn").click() },
  { label: S.layout?.refM3U ? "Change category playlist URL…" : "Use a category playlist URL (e.g. FastChannels feed)…", run: () => prompt2("Category playlist",
      "An M3U URL whose <code>group-title</code>s label your channels, e.g. a FastChannels feed (<code>http://host:5523/feeds/default/m3u/gracenote</code>). Matched by Gracenote station ID, then name. Leave blank to stop using one.",
      S.layout.refM3U || "", "Use", v => { S.layout.refM3U = v; persistLayout(); if (v) loadRefM3U(v); }) },
  "-",
  { label: "Arrange groups…", run: () => arrangeGroupsDialog() },
  { label: "Sort every group by…", run: () => openMenu(SORTS.map(([k, label]) => ({ label, run: () => sortGroups(S.layout.groups.map(g => g.id), k).then(afterSort) })), $("#moreBtn")) },
  { label: "Remove empty groups", run: () => { S.layout.groups = S.layout.groups.filter(g => (S.layout.members[g.id] || []).length); touch(); } },
  "-",
  { label: "Remove missing channels…", run: () => {
      const m = [...S.channels.values()].filter(c => c.missing);
      if (!m.length) return toast("No missing channels.", "ok");
      confirm2("Remove missing channels", `Remove ${m.length} missing channel${m.length === 1 ? "" : "s"} (${esc(m.slice(0, 5).map(c => c.name).join(", "))}${m.length > 5 ? "…" : ""}) from your groups? They won't be saved to the collection any more.`, "Remove", () => { forgetMissing(m.map(c => c.uid)); touch(); });
    } },
  { label: "Mark everything as reviewed", run: () => { markAllReviewed([...S.channels.keys()].filter(u => needsReview(S.channels.get(u)))); persistLayout(); render(); toast("Everything marked reviewed", "ok"); } },
  { label: "Reload channels from DVR", run: () => boot() },
  { label: "About Channels Lineup…", run: () => aboutDialog() },
  { label: "Re-read guide data", run: () => loadGuide(true) },
  { label: "Reset layout (everything → Unsorted)", danger: true, run: () => confirm2("Reset layout", "Moves every channel back to Unsorted and restores the default groups. Nothing changes on the DVR until you Save.", "Reset", async () => { S.dirty = true; await engineOp("reset"); render(); }) },
];
const tool = prefix => TOOL_ITEMS().find(it => it !== "-" && it.label.startsWith(prefix));
const MORE_KEEP = ["Re-file every channel", "Auto-group unsorted using M3U", "Sort every group by", "Remove empty groups", "Remove missing channels"];
$("#addGroupBtn").addEventListener("click", () => addGroupDialog());
$("#rulesBtn").addEventListener("click", e => { e.stopPropagation();
  openMenu([{ label: "", html: `<span class="k" style="font-size:11px">RULES FOR WHICH GROUP?</span>`, run: () => {} },
    ...S.layout.groups.map(g => ({ label: g.name, html: `<span class="swatch" style="display:inline-block;width:9px;height:9px;border-radius:3px;background:${g.color || "#888"};margin-right:6px"></span>${esc(g.name)}`, run: () => rulesDialog(g) }))], e.currentTarget); });
$("#moreBtn").addEventListener("click", e => openMenu([...MORE_KEEP.map(tool).filter(Boolean), "-", tool("About Channels Lineup")].filter(Boolean), e.currentTarget));
$("#managedBtn").addEventListener("click", () => tool("Managed collections").run());

$("#reloadBtn").addEventListener("click", () => { $("#dataPanel").classList.remove("show"); boot(); });
$("#dataBtn").addEventListener("click", e => { e.stopPropagation(); $("#dataConn").innerHTML = `<b>Connected</b> to ${esc(S.dvrAddr || "?")}: ${S.devices.length} sources, ${S.channels.size} channels (hidden ones ignored)`; $("#dataPanel").classList.toggle("show"); });
document.addEventListener("click", e => { if (!e.target.closest("#dataPanel") && !e.target.closest("#dataBtn")) $("#dataPanel").classList.remove("show"); });
$("#guideBtn").addEventListener("click", () => loadGuide(true));
// settings drawer
$("#settingsBtn").addEventListener("click", () => {
  $("#stackMode").value = stackMode();
  $("#stackInfo").innerHTML = S.stackFound ? `Read from your DVR's global client settings (<code>${esc(S.stackFound.key)}</code>). If your main TVs override it per device, set what they use here. Copies Channels stacks into one guide entry aren't treated as duplicates to review.${S.layout.stackBy ? " (You've overridden it.)" : ""}`
    : `Not stored on your DVR, so set this to match your Channels apps (Settings › Manage Sources › Stack Duplicates). Copies Channels stacks into one guide entry aren't treated as duplicates to review.`; $("#setInfo").textContent = `DVR: ${S.dvrAddr || "?"} · your layout is saved in channels_layout.json next to the script.`; $("#settings").classList.toggle("show"); });
$("#closeSettings").addEventListener("click", () => $("#settings").classList.remove("show"));
$("#exportBtn").addEventListener("click", () => tool("Export layout").run());
$("#diagBtn").addEventListener("click", async () => {
  const text = await (await fetch("/local/diagnostics")).text();
  modal(`<h3>Diagnostics</h3><p>Paste this into a bug report. It has no addresses, source names or channel names; check it if you like.</p>
    <textarea readonly style="width:100%;height:320px;font:12px ui-monospace,Menlo,monospace;background:var(--panel2);color:var(--text);border:1px solid var(--line);border-radius:8px;padding:8px">${esc(text)}</textarea>
    <div class="row"><button data-cancel>Close</button><button class="primary" data-ok>Copy</button></div>`, async () => {
      try { await navigator.clipboard.writeText(text); toast("Diagnostics copied", "ok"); }
      catch { toast("Couldn't copy automatically: select the text and copy it.", "err"); }
    }, true);
});
$("#importBtn").addEventListener("click", () => tool("Import layout").run());
$("#resetBtn").addEventListener("click", () => tool("Reset layout").run());
$("#stackMode").addEventListener("change", e => { S.layout.stackBy = e.target.value; persistLayout(); render(); toast(`Stacking by ${e.target.value === "guide" ? "guide data" : "channel number"}`, "ok"); });
$("#compactCols").addEventListener("change", e => { S.layout.compact = e.target.checked; persistLayout(); render(); });
$("#jumpSel").addEventListener("change", e => { const gid = e.target.value; e.target.value = ""; if (!gid) return;
  const g = S.layout.groups.find(g => g.id === gid); if (g?.collapsed) { g.collapsed = false; persistLayout(); render(); } scrollToGroup(gid); });
$("#fileIn").addEventListener("change", async e => {
  const f = e.target.files[0]; if (!f) return;
  try { const lay = JSON.parse(await f.text()); if (!lay.groups) throw new Error("Not a layout file"); lay.rev = S.layout?.rev; S.layout = lay; await reapplyLayout(); toast("Layout imported", "ok"); }
  catch (err) { toast("Import failed: " + err.message, "err"); }
  e.target.value = "";
});
$("#m3uIn").addEventListener("change", async e => {
  const f = e.target.files[0]; if (!f) return;
  try {
    const r = await api("/local/engine/import-m3u", { method: "POST", body: await f.text() });
    if (!r.entries) throw new Error("no #EXTINF entries found");
    mergeDerived(r.channels); takeGuesses(r);
    toast(`${f.name}: ${r.entries} entries, matched ${r.matched} channels (${r.withGroup} with a group). Run Auto-group to use them.`, "ok"); render();
  } catch (err) { toast("M3U import failed: " + err.message, "err"); }
  e.target.value = "";
});
$("#moveBtn").addEventListener("click", () => { moveUids([...S.selected], $("#moveTo").value); S.selected.clear(); touch(); });
$("#clearSel").addEventListener("click", clearSel);
function afterSort() { if (S.numberMode) allGids().forEach(g => renumber(g, true)); touch(); }
function moveSelEdge(top) {
  for (const gid of allGids()) {
    const l = S.layout.members[gid] || []; const sel = l.filter(u => S.selected.has(u)); if (!sel.length) continue;
    const rest = l.filter(u => !S.selected.has(u)); S.layout.members[gid] = top ? [...sel, ...rest] : [...rest, ...sel];
    markReviewed(sel);
  }
  afterSort();
}
$("#toTop").addEventListener("click", () => moveSelEdge(true));
const peekGroupName = label => label; // guessType already gives the group's name
function autoFilePreview(uids) {
  const counts = new Map(); let none = 0;
  for (const u of uids) { const c = S.channels.get(u); if (!c || c.missing || isDyn(c)) continue; const t = guessType(c); if (!t) { none++; continue; }
    const n = peekGroupName(t); counts.set(n, (counts.get(n) || 0) + 1); }
  const parts = [...counts].map(([n, k]) => uids.length === 1 ? n : `${k} → ${n}`);
  if (!parts.length) return none ? "no rule matches" : "";
  return (uids.length === 1 ? "→ " : "") + (parts.length > 3 ? `${parts.slice(0, 3).join(", ")}, …` : parts.join(", ")) + (none ? `, ${none} unmatched` : "");
}
// "File these for me": run the rules on just the selection (an explicit, single action, so no preview)
$("#autoSel").addEventListener("click", async () => {
  if (guidePromise) await guidePromise;
  const r = await engineOp("file-selected", { uids: [...S.selected] }); S.selected.clear(); touch();
  toast((r.moved.length ? `Filed ${r.moved.length}: ${fmtList(r.moved, 4)}` : "Nothing needed to move") + (r.none.length ? ` · no match for ${fmtList(r.none)}` : ""), "ok");
});
$("#toBottom").addEventListener("click", () => moveSelEdge(false));
function setNumberMode(on) {
  S.numberMode = on;
  if (on) allGids().forEach(g => renumber(g)); // fill numbers from current order (keeps ones still in order)
  $("#numMode").classList.toggle("on", on);
  $("#numMode").innerHTML = on ? "Done Numbering" : "#&nbsp;Number Rows";
  $("#applyNums").style.display = on ? "" : "none";
  persistLayout(); render();
  if (on) toast("Type a number on any row (decimals are fine, e.g. 15 goes between 10 and 20), then Sort by my numbers. Enter moves down.", "ok");
}
$("#numMode").addEventListener("click", () => setNumberMode(!S.numberMode));
$("#applyNums").addEventListener("click", async () => {
  const bad = [...document.querySelectorAll(".ord.bad")].length;
  await sortGroups(allGids(), "mine"); touch();
  toast(`Re-ordered by your numbers.${bad ? ` ${bad} row${bad === 1 ? "" : "s"} without a valid number went to the end of ${bad === 1 ? "its" : "their"} group.` : ""}`, "ok");
});
$("#board").addEventListener("input", e => {
  const inp = e.target.closest(".ord"); if (!inp) return;
  const v = inp.value.trim(); S.layout.ord ||= {};
  if (v === "") delete S.layout.ord[inp.dataset.uid]; else S.layout.ord[inp.dataset.uid] = v;
  inp.classList.toggle("bad", v !== "" && !isFinite(parseFloat(v)));
  S.dirty = true; persistLayout(); updateSaveBtn();
});
$("#board").addEventListener("keydown", e => {
  const inp = e.target.closest(".ord"); if (!inp) return;
  if (e.key === "Enter" || e.key === "ArrowDown" || e.key === "ArrowUp") {
    e.preventDefault();
    const all = [...inp.closest(".list").querySelectorAll(".ord")]; const i = all.indexOf(inp);
    const next = all[i + (e.key === "ArrowUp" ? -1 : 1)];
    if (next) { next.focus(); next.select(); }
  }
});
$("#reviewSel").addEventListener("click", () => { const n = [...S.selected].filter(u => needsReview(S.channels.get(u))).length; markAllReviewed([...S.selected]); S.selected.clear(); persistLayout(); render(); toast(`Marked ${n} reviewed`, "ok"); });
$("#forgetSel").addEventListener("click", () => { const n = forgetMissing([...S.selected]); toast(`Removed ${n} missing channel${n === 1 ? "" : "s"}`, "ok"); touch(); });
document.addEventListener("keydown", e => {
  if (e.target.matches("input,select,[contenteditable]")) return;
  if (e.key === "Escape") { clearSel(); closeMenu(); $("#drawer").classList.remove("show"); }
  if (e.key === "/") { e.preventDefault(); $("#search").focus(); }
});
window.addEventListener("beforeunload", e => { if (S.dirty) { e.preventDefault(); e.returnValue = ""; } });

/* ---------- Which DVR (Settings → Channels DVR; also offered when it can't be reached) ---------- */
const bareAddr = a => String(a || "").replace(/^https?:\/\//, "");
function showDvrSetting() {
  if (document.activeElement !== $("#dvrAddr")) $("#dvrAddr").value = bareAddr(S.dvrAddr);
  $("#dvrInfo").innerHTML = S.dvrFrom === "app" && !S.dvrDefault ? "Set here."
    : !S.dvrAddr ? "Not set yet."
    : S.dvrFrom === "app" ? `Set here. <a href="#" id="dvrReset">Use ${esc(bareAddr(S.dvrDefault))} instead</a> (from ${({ "command line": "the command line", CHANNELS_DVR: "CHANNELS_DVR", default: "the default" })[S.dvrDefaultFrom] || "the command line or CHANNELS_DVR"}).`
    : `From ${S.dvrFrom === "CHANNELS_DVR" ? "the CHANNELS_DVR setting" : "the command line"}; an address entered here takes priority.`;
}
async function connectDvr(addr) {
  if (!addr && !S.dvrDefault) return toast("Enter your Channels DVR's address, e.g. 192.168.1.50:8089", "err");
  let r;
  try { r = await api("/local/dvr", { method: "POST", body: JSON.stringify({ dvr: addr || null }) }); } // test it first
  catch (e) { return toast(e.why || e.message, "err"); }
  const doSwitch = async () => {
    try {
      await api("/local/dvr", { method: "PUT", body: JSON.stringify({ dvr: addr || null }) });
      toast(`Connected to ${bareAddr(r.dvr)} (${r.sources} sources)`, "ok");
      $("#settings").classList.remove("show"); await boot(); refreshUpdate();
    } catch (e) { toast(e.message, "err"); }
  };
  const was = bareAddr(S.dvrAddr);
  if (S.channels.size && was && bareAddr(r.dvr) !== was)
    confirm2("Switch to another DVR?", `Your groups list channels from ${esc(was)}. On another DVR, channels that aren't there show as missing until you remove them, and saving writes that DVR's collections.`, "Switch", doSwitch);
  else doSwitch();
}
$("#dvrConnect").addEventListener("click", () => connectDvr($("#dvrAddr").value.trim()));
$("#dvrAddr").addEventListener("keydown", e => { if (e.key === "Enter") connectDvr(e.target.value.trim()); });
document.addEventListener("click", e => {
  if (e.target.id === "dvrReset") { e.preventDefault(); connectDvr(null); }
  if (e.target.id === "dvrFixBtn") connectDvr($("#dvrFix").value.trim());
});
document.addEventListener("keydown", e => { if (e.target.id === "dvrFix" && e.key === "Enter") connectDvr(e.target.value.trim()); });

/* ---------- About ---------- */
const REPO = "https://github.com/orangator96/channels-lineup";
function versionText() { const b = S.build || {}; return `${S.version || ""}${b.ref && b.ref !== "v" + S.version ? ` (${b.ref})` : ""}`; }
function aboutDialog() {
  const b = S.build || {}, row = (k, v) => v ? `<tr><td class="k" style="padding:3px 14px 3px 0;white-space:nowrap">${k}</td><td>${v}</td></tr>` : "";
  const when = b.built ? new Date(b.built).toLocaleString([], { dateStyle: "medium", timeStyle: "short" }) : "";
  modal(`<h3>Channels Lineup</h3>
    <p style="margin-top:0">Groups and orders your Channels DVR channels into collections, and keeps them current.</p>
    <table style="font-size:13px;margin:6px 0 10px">
      ${row("Version", esc(S.version || "?"))}
      ${row(/^v\d/.test(b.ref || "") ? "Release" : "Branch", b.ref ? `<a href="${REPO}/tree/${encodeURIComponent(b.ref)}" target="_blank" rel="noopener">${esc(b.ref)}</a>` : "")}
      ${row("Commit", b.commit ? `<a href="${REPO}/commit/${esc(b.commit)}" target="_blank" rel="noopener"><code>${esc(b.commit.slice(0, 7))}</code></a>` : "")}
      ${row("Built", esc(when))}
      ${row("Running from", esc(b.from || "") + (S.python ? ` · Python ${esc(S.python)}` : ""))}
    </table>
    <p><b>Written by Claude</b>, Anthropic's AI, working with <a href="https://github.com/orangator96" target="_blank" rel="noopener">orangator96</a>, who came up with it, directed it, and tested it against a real DVR. Most of the code, tests and documentation were generated by Claude.</p>
    <p class="k">MIT license · Not affiliated with Fancy Bits or Channels.</p>
    <div class="setbtns" style="margin:8px 0">
      <a href="${REPO}" target="_blank" rel="noopener">GitHub ↗</a> · <a href="#" data-help="top">User Guide</a> · <a href="${REPO}/releases" target="_blank" rel="noopener">Releases ↗</a> · <a href="${REPO}/issues/new/choose" target="_blank" rel="noopener">Report a problem ↗</a></div>
    <div class="row"><button type="button" id="aboutDiag">Copy diagnostics…</button><button data-cancel style="display:none">Close</button><button class="primary" data-ok>Close</button></div>`, () => {});
  $("#aboutDiag").onclick = () => { $("#modalBg").classList.remove("show"); $("#diagBtn").click(); };
}
document.addEventListener("click", e => { if (e.target.id === "aboutLink") { e.preventDefault(); aboutDialog(); } });

/* ---------- Help: the User Guide (docs/USER_GUIDE.md, built into the server) ---------- */
const helpLink = slug => `<button type="button" class="helpq" data-help="${slug}" title="Help">?</button>`;
const slugOf = h => h.trim().toLowerCase().replace(/[^a-z0-9 -]/g, "").replace(/ /g, "-");
function mdInline(t) {
  return esc(t).replace(/`([^`]+)`/g, "<code>$1</code>").replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>").replace(/(^|[^*])\*([^*\s][^*]*)\*/g, "$1<i>$2</i>")
    .replace(/\[([^\]]+)\]\(([^)]+)\)/g, (m, txt, href) => {
      const a = href.replace(/&amp;/g, "&"), hash = a.includes("#") ? a.slice(a.indexOf("#") + 1) : "";
      if (a.startsWith("#") || /USER_GUIDE\.md/.test(a)) return `<a href="#" data-help="${esc(hash || "top")}">${txt}</a>`;
      const url = /^https?:/.test(a) ? a : "https://github.com/orangator96/channels-lineup/blob/main/" + a.replace(/^\.\.\//, "");
      return `<a href="${esc(url)}" target="_blank" rel="noopener">${txt}</a>`;
    });
}
// A small Markdown renderer for the guide: headings, paragraphs, lists, tables, inline code/bold/italic/links.
function mdToHtml(md) {
  const L = md.replace(/\r/g, "").split("\n"), out = [], toc = [];
  let i = 0;
  const para = [];
  const flush = () => { if (para.length) { out.push(`<p>${mdInline(para.join(" "))}</p>`); para.length = 0; } };
  while (i < L.length) {
    const l = L[i];
    let m;
    if (!l.trim()) { flush(); i++; continue; }
    if ((m = l.match(/^(#{1,4}) (.+)$/))) { flush(); const lv = m[1].length, id = slugOf(m[2]); if (lv === 2) toc.push([id, m[2]]);
      out.push(`<h${lv} id="help-${id}">${mdInline(m[2])}</h${lv}>`); i++; continue; }
    if (/^\|/.test(l)) { flush(); const rows = []; while (i < L.length && /^\|/.test(L[i])) rows.push(L[i++]);
      const cells = r => r.replace(/^\||\|$/g, "").split("|").map(c => mdInline(c.trim()));
      out.push(`<table><tr>${cells(rows[0]).map(c => `<th>${c}</th>`).join("")}</tr>${rows.slice(2).map(r => `<tr>${cells(r).map(c => `<td>${c}</td>`).join("")}</tr>`).join("")}</table>`); continue; }
    if ((m = l.match(/^(\s*)([-*]|\d+\.) (.*)$/))) { flush(); const ordered = /\d/.test(m[2]), items = [];
      while (i < L.length && (m = L[i].match(/^(\s*)([-*]|\d+\.) (.*)$/))) { let text = m[3]; i++;
        while (i < L.length && L[i].trim() && /^\s{2,}\S/.test(L[i]) && !/^\s*([-*]|\d+\.) /.test(L[i])) text += " " + L[i++].trim();
        items.push(`<li>${mdInline(text)}</li>`); }
      out.push(`<${ordered ? "ol" : "ul"}>${items.join("")}</${ordered ? "ol" : "ul"}>`); continue; }
    para.push(l.trim()); i++;
  }
  flush();
  return { html: out.join("\n"), toc };
}
let helpLoaded = null;
async function openHelp(slug = "") {
  $("#help").classList.add("show");
  if (!helpLoaded) helpLoaded = fetch("/local/help").then(r => r.text()).then(md => {
    const { html, toc } = mdToHtml(md);
    $("#helpBody").innerHTML = html;
    $("#helpToc").innerHTML = `<option value="">Contents…</option>` + toc.map(([id, t]) => `<option value="${id}">${esc(t)}</option>`).join("");
  });
  await helpLoaded;
  const el = slug && slug !== "top" ? document.getElementById("help-" + slug) : null;
  if (el) { el.scrollIntoView({ block: "start" }); el.classList.remove("flash"); void el.offsetWidth; el.classList.add("flash"); }
  else if (slug === "top") $("#helpBody").scrollTop = 0;
}
$("#helpBtn").addEventListener("click", () => $("#help").classList.contains("show") ? $("#help").classList.remove("show") : openHelp());
$("#closeHelp").addEventListener("click", () => $("#help").classList.remove("show"));
$("#helpToc").addEventListener("change", e => { if (e.target.value) openHelp(e.target.value); e.target.value = ""; });
document.addEventListener("click", e => { const h = e.target.closest("[data-help]"); if (!h) return; e.preventDefault(); e.stopPropagation(); openHelp(h.dataset.help); }, true);
document.addEventListener("keydown", e => { if (e.key === "Escape" && $("#help").classList.contains("show") && !$("#modalBg").classList.contains("show")) $("#help").classList.remove("show"); });

/* ---------- Scheduled / manual update (runs on the server, see "Automatic Updates" in Settings) ---------- */
const fmtTime = t => { if (!t) return ""; const d = new Date(t * 1000), today = d.toDateString() === new Date().toDateString();
  return d.toLocaleString([], today ? { hour: "numeric", minute: "2-digit" } : { weekday: "short", hour: "numeric", minute: "2-digit" }); };
const everyText = m => !m ? "off" : m % 1440 === 0 ? (m === 1440 ? "once a day" : `every ${m / 1440} days`) : m % 60 === 0 ? (m === 60 ? "every hour" : `every ${m / 60} hours`) : `every ${m} minutes`;
S.upd = null;
async function refreshUpdate(fromPoll = false) {
  let st; try { st = await api("/local/update"); } catch { return; }
  S.upd = st;
  const last = st.history?.[0];
  $("#updStatus").textContent = st.running ? "Updating…" : [last ? `Updated ${fmtTime(last.finished)}` : "", st.next ? `next ${fmtTime(st.next)}` : st.every ? "" : "auto-update off"].filter(Boolean).join(" · ");
  renderUpdateSettings();
  // the layout changed on the server (scheduled update): reload, unless you're in the middle of something
  if (fromPoll && S.layout && st.rev > (S.layout.rev || 0) && !st.running && !$("#modalBg").classList.contains("show") && !S.dragUids && !saveTimer) reloadAfterUpdate();
}
function renderUpdateSettings() {
  const st = S.upd; if (!st) return;
  const sel = $("#updEvery");
  if (document.activeElement !== sel) sel.value = st.everyFrom === "app" ? String(st.every) : "";
  sel.options[0].textContent = `Default (${st.everyFrom === "env" ? `${everyText(st.every)}, from UPDATE_EVERY` : "every hour"})`;
  $("#updInfo").innerHTML = (st.every ? `Checks ${everyText(st.every)}${st.next ? `; next ${esc(fmtTime(st.next))}` : ""}.` : "Automatic updates are off; use <b>↻ Update Now</b>.") +
    " Channels re-reads M3U playlists once a day by default (each source can be set to refresh more often), so an hourly check picks up new channels soon after the DVR does. A check that finds nothing writes nothing.";
  $("#updHistory").innerHTML = (st.history || []).slice(0, 8).map(r => {
    const lines = [
      ...(r.new || []).map(x => `New: ${esc(x.name)} (${esc(x.source)}) → ${esc(x.group)}${x.why ? ` <span class="t">· ${esc(x.why)}</span>` : ""}`),
      ...(r.gone || []).map(x => `Ended: ${esc(x.name)} (${esc(x.source)})`),
      ...(r.saved || []).map(x => `Saved “${esc(x.name)}”: ${x.items} channels (+${x.added} −${x.removed})`),
      ...(r.skipped || []).map(x => `<span class="sk">Not saved: ${esc(x)}</span>`),
    ];
    const cls = r.status === "error" ? "er" : r.status === "skipped" ? "sk" : "";
    return `<div class="updrow"><span class="t">${esc(fmtTime(r.finished))} · ${r.trigger === "manual" ? "Update Now" : "scheduled"}</span> <span class="${cls}">${esc(r.summary)}</span>${lines.length ? `<ul>${lines.slice(0, 12).map(l => `<li>${l}</li>`).join("")}${lines.length > 12 ? `<li>…and ${lines.length - 12} more</li>` : ""}</ul>` : ""}</div>`;
  }).join("") || `<p class="k">No updates have run yet.</p>`;
}
async function reloadAfterUpdate() {
  const last = S.upd?.history?.[0];
  await boot();
  if (last && last.status !== "skipped") note(`Updated ${fmtTime(last.finished)}: ${last.summary}.${(last.new || []).length ? " New channels are flagged for review." : ""}`, last.status === "error" ? "bad" : "");
}
async function updateNow() {
  const btn = $("#updateBtn"); if (btn.classList.contains("busy")) return;
  btn.classList.add("busy"); btn.textContent = "↻ Updating…"; $("#updStatus").textContent = "Checking the DVR…";
  try {
    await flushLayout();
    const r = await api("/local/update", { method: "POST" });
    await refreshUpdate();
    await boot();
    const extra = (r.skipped || []).length ? ` Not saved: ${r.skipped.join("; ")}.` : "";
    note(`Update: ${r.summary}.${extra}`, r.status === "error" ? "bad" : (r.status === "skipped" || extra) ? "warn" : "");
    toast(r.status === "ok" ? `Update: ${r.summary}` : `Update ${r.status}: ${r.summary}`, r.status === "ok" ? "ok" : "err");
  } catch (e) { toast(e.why ? e.why : /→ 409/.test(e.message) ? "An update is already running" : "Update failed: " + e.message, "err"); }
  finally { btn.classList.remove("busy"); btn.textContent = "↻ Update Now"; refreshUpdate(); }
}
$("#updateBtn").addEventListener("click", updateNow);
$("#updEvery").addEventListener("change", async e => {
  const v = e.target.value;
  try { S.upd = await api("/local/update", { method: "PUT", body: JSON.stringify({ every: v === "" ? null : Number(v) }) }); renderUpdateSettings(); refreshUpdate();
    toast(v === "0" ? "Automatic updates off" : `Automatic updates: ${everyText(S.upd.every)}`, "ok"); }
  catch (err) { toast("Couldn't change the schedule: " + err.message, "err"); }
});
setInterval(() => refreshUpdate(true), 30000);

/* ---------- Boot ---------- */
// First run: no DVR address from Settings, CHANNELS_DVR or the command line yet
function showSetup(cfg) {
  S.dvrAddr = ""; S.dvrFrom = cfg.dvrFrom; S.dvrDefault = cfg.dvrDefault; S.version = cfg.version; S.build = cfg.build || {}; S.python = cfg.python;
  showDvrSetting();
  $("#aboutLine").innerHTML = `Channels Lineup ${esc(versionText())} · <a href="#" id="aboutLink">About…</a>`;
  $("#dvrDot").className = "dot"; $("#dvrStatus").textContent = "No DVR set";
  $("#board").innerHTML = `<div class="loading setup"><h2 style="margin:0 0 10px">Welcome to Channels Lineup</h2>
    Enter the address of your Channels DVR server: its IP or hostname, with port 8089.<br>
    It's the address you use to open the DVR's web admin${cfg.hostAlias ? `, or <code>${esc(cfg.hostAlias)}:8089</code> if the DVR runs on this same server` : ""}.<br><br>
    <span style="display:inline-flex;gap:6px"><input type="text" id="dvrFix" placeholder="192.168.1.50:8089" style="width:240px" autofocus><button class="primary" id="dvrFixBtn">Connect</button></span>
    <br><br><span class="k">You can change it later in ⚙ Settings → Channels DVR. <a href="#" data-help="getting-started">Help</a></span></div>`;
  $("#dvrFix").focus();
}
async function boot() {
  clearNotes();
  try {
    const cfg0 = await api("/local/config");
    if (!cfg0.dvr) return showSetup(cfg0);
    await loadAll();
    const opened = adoptLayout(await api("/local/engine/open", { method: "POST", body: "{}" }));
    await refreshAnalysis();
    S.dirty = !!S.layout.unsaved; // unsaved changes survive a reload
    $("#includeUnsorted").checked = S.layout.includeUnsorted !== false;
    $("#autoNew").checked = S.layout.autoNew !== false;
    $("#playlistGroups").checked = S.layout.playlistGroups !== false;
    S.status = "";
    const matchedFor = S.layout.collection;
    fillCollSel(); if (S.layout.collection !== matchedFor) await engineOp("match");
    renderChips(); render();
    const removed = opened.removed || [], removedNames = opened.removedNames || [];
    loadGuide().then(async () => {
      await refreshAnalysis();
      const arrived = (opened.arrived || []).length;
      const placed = arrived ? (await engineOp("file-new", { uids: opened.arrived })).placed : 0;
      const msgs = [];
      if (arrived) msgs.push(`${arrived} new channel${arrived === 1 ? "" : "s"} found` + (placed ? ` — ${placed} filed into groups` : "") + (arrived - placed ? `, ${arrived - placed} in Unsorted` : "") + ". Review, then Save.");
      if (removed.length) msgs.push(`${removed.length} channel${removed.length === 1 ? " is" : "s are"} no longer on the DVR and now marked missing: ${removedNames.slice(0, 6).join(", ")}${removedNames.length > 6 ? "…" : ""}.`);
      if (arrived || removed.length) { S.dirty = true; persistLayout(); render(); note(msgs.join(" "), "warn"); }
      if (!S.layout.tipSeen) toast("Tip: drag channels to move them · right-click a channel for actions · ⌘/Ctrl- or Shift-click to select several");
      else persistLayout();
    });
    staleBanner();
    if (!S.channels.size) note("The DVR returned no channels.", "bad");
    if (S.offline?.size) note(`Couldn't load channels from ${fmtList([...S.offline.values()])}. ${opened.offlineKept ? `${opened.offlineKept} of their channels are marked missing but keep their places and are still saved.` : ""} Try Reload channels.`, "bad");
    if (S.deletedWarn) { note(S.deletedWarn, "warn"); S.deletedWarn = null; }
    if (S.missingWarn) { note(S.missingWarn, "bad"); S.missingWarn = null; }
    if (S.m3uSummary) {
      $("#m3uStatus").textContent = S.m3uSummary.replace(/ · couldn't read:.*$/, "").replace("Read M3U groups for", "Categories found for");
      if (/couldn't/.test(S.m3uSummary)) note(`Couldn't read the playlist for ${S.m3uSummary.split("couldn't read: ")[1].replace(" (use ••• → Import M3U file)", "")}. Those channels are categorized by guide data and name instead. To use the playlist file directly: Sources… → Advanced.`, "warn");
    }
    if (S.refSummary) note(S.refSummary);
  } catch (e) {
    try { const cfg = await api("/local/config"); S.dvrAddr = cfg.dvr; S.dvrFrom = cfg.dvrFrom; S.dvrDefault = cfg.dvrDefault; S.version = cfg.version; S.build = cfg.build; showDvrSetting(); } catch {}
    $("#dvrDot").className = "dot bad"; $("#dvrStatus").textContent = "Can't reach DVR";
    $("#board").innerHTML = `<div class="loading">Couldn't talk to your Channels DVR.<br><br><code>${esc(e.why || e.message)}</code><br><br>Enter your DVR's address (IP or hostname, port 8089):<br><br>
      <span style="display:inline-flex;gap:6px"><input type="text" id="dvrFix" value="${esc(bareAddr(S.dvrAddr || ""))}" placeholder="192.168.1.50:8089" style="width:240px"><button class="primary" id="dvrFixBtn">Connect</button></span></div>`;
  }
}
boot().then(() => refreshUpdate());
</script>
</body>
</html>
"""
# docs/USER_GUIDE.md, shown in the app's Help panel (built in by build.py so the two always match)
GUIDE = r"""# Channels Lineup: User Guide

How to use Channels Lineup once it's running. Installation is in the [README](../README.md). The guide is also in
the app: click **?** in the toolbar, or a **?** next to a feature.

## Getting started

1. **Open the app** and enter your Channels DVR's address: its IP or hostname with port 8089 (e.g.
   `192.168.1.50:8089`), the same address you use for the DVR's web admin. Every channel from every source starts
   in **Unsorted**.
2. **Set up your sources first: click Sources…** For each source, choose:
   - **Include**: a normal source.
   - **Include as dynamic**: a source whose channels come and go, such as live sports events. Its channels always
     go to their own group, sorted automatically, and ended ones disappear on their own. See [Sources](#sources).
   - **Exclude**: left out of your collections.

   Do this before filing, so event channels don't end up spread across your groups.
3. **Choose the collection** in the header: an existing one, such as one you made in Channels, or **New…** to
   create one. If it already has channels, they're placed as it has them.
4. **Click Auto-file** at the top of the Unsorted column. A list of moves appears ("CNN → News · name matches
   CNN"), each with a switch. Switch off any you disagree with, then click **Move**.
5. **Arrange.** Drag channels between groups and drag columns to reorder groups. Use **+ Group** to add a group and
   **Rules…** to change what gets filed where (see [Groups](#groups) and [Rules](#rules)).
6. **Save.** Check the result with **Preview**, then click **Save to DVR**. The collection's previous contents are
   kept, so you can go back (see [Earlier versions](#earlier-versions)).
7. **Show the collection in Channels.** In the DVR's web admin, go to Settings → **Channel Collections** →
   **Add Collection** and add it. A collection only appears in the Channels apps once it's added there; see
   [Showing collections in Channels](#showing-collections-in-channels).
8. **Leave it running.** New channels are filed and saved automatically and flagged for review
   (**Status ▾ → Needs Review**).

Moving to a new install? ⚙ Settings → **Export layout** on the old one and **Import layout** on the new one brings
your groups, rules and choices across.

## The screen

| Area | What's there |
|---|---|
| Header | Connection status (click it for what was loaded and any problems) · **↻ Update Now** · the collection to save into · **New…** · **Sources…** · **Collections…** · **Preview** · **Save to DVR** |
| Toolbar | Filters: search (`/`), **Show** (sources), **Status** (Needs Review, New, Duplicates, Missing, Stacked; turn on several to combine them). Tools: Jump to Group, **+ Group**, **Rules…**, Arrange Groups, **# Number Rows**, ••• more (including **About**), ⚙ Settings, **?** Help |
| Board | One column per group, in saved order. **Unsorted** is first; **Excluded** is last and is never saved |

Hover over a channel for its details: source, number, Gracenote ID, guide content, and the rule that filed it.
Channels hidden on the DVR don't appear and aren't saved.

## Moving and arranging channels

- Click a channel to select it; ⌘/Ctrl-click or Shift-click to select several. Drag them, or use the bar at the
  bottom of the screen.
- Right-click a channel for its actions.
- **# Number Rows** shows a position box on every channel. Type positions (10, 20, 30; decimals go in between),
  then click **Sort by My Numbers**.

## Groups

A group is a column on the board and a section of the saved collection, in board order.

- **Add a group:** **+ Group** in the toolbar, the **+ Add Group** column at the end of the board, or a column's
  **⋯ → Add group after this…**.
- **Reorder:** drag a column header, use **⋯ → Move left / Move right**, or **Arrange Groups** for a compact list.
- **Column ⋯ menu:** Rules…, Re-file this group…, sort (by number, name, source and more), Rename…, Change
  colour, Collapse, where the group is saved, and Delete group (its channels go back to Unsorted).
- **Where a group is saved:** see below.

### Saving a group to its own collection

Each group is saved in one of three ways, chosen in its column's **⋯** menu:

| Choice | Result |
|---|---|
| **Save in *main collection* only** (default) | The group is a section of the main collection, such as All Channels |
| **Save to a separate collection only** | The group becomes its own collection, such as "Sports", and is left out of the main one |
| **Save to both** | The group is in the main collection and also in its own collection |

A separate collection is named after the group. The next **Save to DVR** creates it, or uses an existing collection
with that name. Like any new collection, it then has to be added in Channels to show up in the apps (see
[Showing collections in Channels](#showing-collections-in-channels)).

Separate collections suit groups you want as their own tab or filter in the Channels apps: Sports, Kids, or an
event source. Switching a group back to the main collection only stops updating its separate collection; the
collection stays on the DVR until you remove it in Channels. **Collections…** lists every collection the app
writes.

## Rules

Rules decide which group a channel goes to. Every group has its own rules; open them with **Rules…** in the
toolbar (then pick the group) or the column's **⋯ → Rules…**.

### How a channel is filed

The rules of all groups are checked together and the first match decides:

1. Your own **rules with conditions**, in board order.
2. For **antenna** channels: the network affiliation the DVR reports, then name words, then a network name in the
   channel's name, then guide data (a category filling at least 55% of the next 24 hours). Anything left goes to
   the group marked **Antenna channels that nothing else matches go here**.
3. For channels from **playlists**: the playlist group or genre. A playlist group no rule recognizes becomes a group
   with that name (switch this off in ⚙ Settings → **Playlist groups become groups**). Labels that aren't
   categories are skipped: quality tags such as HD or 4K, catch-alls such as "General", and a label every
   channel of a source has.
4. **Guide data:** the kind of program that fills most of the next 24 hours.
5. **DVR categories:** categories the DVR itself lists for the channel.
6. **Channel name or call sign.**

Within each step, rules you added are checked before the default rules. A channel no rule matches stays in Unsorted.

### The Rules dialog

The dialog lists the group's rules. Each rule is either a word list or a rule with conditions.

- **Add a word:** type it in the rule's box and press Enter (several at once: separate them with commas). Click ×
  on a word to remove it.
- **Add a rule:** **+ Rule with conditions**, or **+ Word list…** and pick the kind.
- **Delete a rule:** the bin icon.
- **Restore defaults** puts back the rules the group started with; rules you added stay.
- The bottom line shows, as you edit, how many channels the rules match and how many would move.
- **Save rules** keeps the changes and lists the channels that would move, each with a switch. Switch off any that
  should stay where they are, then click **Move**. Cancel there keeps the rules without moving anything.

### Word lists

| Kind | Matches |
|---|---|
| Channel name or call sign | Words in the channel's name or call sign |
| Playlist group or genre | The M3U `group-title` or `tvc-guide-genres` of playlist channels |
| Guide category | Gracenote categories of the programs the channel airs over the next 24 hours |
| DVR channel category | Categories the DVR lists for the channel |
| Broadcast network (antenna) | An antenna channel's network affiliation, or a network name in its name |
| Guide language | The language of most of the channel's guide, e.g. `es` |

Each list matches its words one of four ways: **whole word** (`cnn` matches "CNN International", not "CNNi"),
**word starting with** (`document` matches "Documentary"), **contains** (anywhere in the text) or
**is exactly**. Upper and lower case don't matter. A word written `/like this/` is a regular expression (shown in
a code font).

Two switches appear on some lists: **Also use for antenna channels** (name lists) and **Wins outright when it's at
least half the day** (guide lists: the group wins whenever this category fills half of the next 24 hours, before
any other category is considered).

### Rules with conditions

A rule with conditions matches when **all** of its conditions match (or **any**, if you choose). Conditions:

| Condition | Example |
|---|---|
| Name or call sign contains | `4K` |
| Source is | YouTube TV |
| Playlist group contains | `Sports` |
| Guide airs at least N% of a category | 50% of `Sports` |
| DVR category contains | `Movie` |
| Gracenote ID is | `10035, 10036` |
| Channel number between | 2 and 69.9 |
| Antenna channel | yes / no |
| Affiliate contains | `NBC` |
| HD | yes / no |

These rules are checked before everything else, so they're the way to override the defaults for particular channels.

### Default rules

Every group starts with default rules for its category: News, Sports, Movies, Kids & Family, and so on. They're
ordinary rules: edit them like any other. An edited default is labelled *default, edited*. A default you haven't
edited is updated when a later version improves it. Deleting a group deletes its rules.

### Examples

**A channel keeps going to the wrong group.** Open the right group's Rules…, add the channel's name to
**Channel name or call sign**, and save. If another group's rule wins, add a rule with conditions instead
(*Name or call sign contains* the name); those are checked first.

**A group for 4K channels.** + Add Group, name it "4K". In its Rules…, click **+ Rule with conditions** and set
*Name or call sign contains* `4K`. Save, and turn on the moves.

**Everything from one source in one group.** + Rule with conditions: *Source is* that source.

**A group per playlist group.** + Add Group "Anime". In its Rules…, **+ Word list… → Playlist group or genre**,
add `anime`. Playlist channels in an "Anime" group-title go there.

**Split sports events from sports networks.** Make a "Sports Events" group with a rule *Guide airs at least*
70% of `Sports event`. Channels that mostly air live events go there; ESPN and the like stay in Sports.

## Filing and re-filing

- **Auto-file** (top of the Unsorted column) files everything in Unsorted by the rules.
- **Re-file this group…** (column ⋯) and **••• → Re-file every channel…** check channels already filed.
- **File these for me** (bottom bar, with channels selected) files just those channels.

Each shows the proposed moves with a switch, and nothing moves until you click **Move**. A move you switch off is
remembered and comes back switched off next time.

## Duplicates and stacks

The same channel can come from several sources (antenna, TV Everywhere, a playlist). The app matches copies by
Gracenote station ID, guide ID and name; channels with different station IDs are never duplicates. The copy from
the highest-priority source (the order on the DVR's sources page) is kept and the others go to **Excluded**.

- A **dup** pill marks a duplicated channel: orange is undecided, green is decided. Click it to compare the copies
  side by side (logo, number, Gracenote ID, guide content, source priority, and why they match), then choose
  **Keep this one** or **Not a duplicate**.
- **••• → Resolve duplicates by source priority…** decides all of them at once.
- **Stacks:** when Channels' "Stack Duplicates" setting merges copies into one guide entry, the app treats them as
  one channel, marked with a blue **×2**, and moves them together.

## Sources

**Sources…** lists every source on the DVR. For each one, choose how it's used and give it a short label (shown on
every channel from it).

| Setting | Use it for | What happens |
|---|---|---|
| **Include** | Regular sources: antenna, TV Everywhere, FAST playlists | Channels are filed by the rules into your groups. A channel that disappears stays in place, marked missing |
| **Include as dynamic** | Event sources, whose channels come and go: live games, pay-per-view, PrismCast or FastChannels event feeds | All the source's channels go into one group, kept sorted. New events are added automatically; ended events are removed, not marked missing |
| **Exclude** | Sources you don't want in any collection | Channels are left out of everything the app saves |

For a dynamic source, choose its group (an existing one, or **New group…**) and the order its channels are sorted
in, such as by channel number or by name. Rules and duplicate checks don't apply to its channels. A dynamic
source's group is often saved as its own collection, giving an "Events" tab in the Channels apps (see
[Saving a group to its own collection](#saving-a-group-to-its-own-collection)).

**Show ▾** in the toolbar only filters what's on screen; it doesn't change what's saved.

## Saving to the DVR

Choose the collection in the header (or create one with **New…**), check it with **Preview**, then click
**Save to DVR**. The confirmation lists every collection that will be written.

- The app replaces only a collection's channel list. It never renames or deletes a collection.
- Groups saved separately are written to their own collections. **Collections…** lists every collection the app
  writes and its state.
- If a collection was changed in Channels since the app last saved it, the confirmation says so before
  overwriting it.
- If a collection the app writes is deleted in Channels, the app stops writing it and flags the group. The group's
  ⋯ menu can recreate it or stop saving it separately.
- **Unsorted** is saved at the end of the main collection (switch this off in ⚙ Settings). **Excluded** never is.

### Showing collections in Channels

The app writes collections on the DVR, but Channels shows a collection in its apps only after it's added in the DVR's
settings. In the DVR's web admin, go to Settings → **Channel Collections**, click **Add Collection** and pick the
collection. Do this once for each collection the app creates: the main one, and each group saved separately. The
order there is the order the collections appear in the apps. After a save that creates a collection, the app
reminds you.

### Earlier versions

Before each save over a collection, the app keeps what it held: the last 10 versions per collection. To go back,
open **Collections…**, click **Versions…** next to the collection and choose **Restore**. The current contents
are kept as a version too, so a restore can be undone.

A restored collection counts as changed in Channels: automatic updates leave it alone, and the next **Save to DVR**
asks before overwriting it.

## New and missing channels

- **New channels** go to Unsorted, or are filed by the rules when **Auto-file new channels** is on (⚙ Settings).
  They're flagged **new**; find them with **Status ▾ → New** or **Needs review**.
- **Missing channels** (no longer on the DVR) stay where they are, marked *missing*, and are still saved. Remove
  them with **Remove missing** in a column's ⋯ menu or **•••**.
- If a whole source fails to load, its channels keep their places and aren't marked missing.

## Automatic updates

The app checks the DVR on a schedule (every hour by default) and when you click **↻ Update Now**. Each update:

- files new channels by the rules and flags them for review (a new lower-priority copy of a channel you already
  have goes to Excluded; channels no rule matches go to Unsorted);
- adds new events to event-source groups and removes ended ones;
- marks removed channels missing, leaving them in place;
- saves each collection whose contents changed.

An update doesn't save when:

| Situation | What happens |
|---|---|
| A source didn't load | The update is skipped and tried again next time |
| You have unsaved changes in the app | New channels are filed; nothing is written to the DVR until you click **Save to DVR** |
| A collection was changed in Channels since the app last saved it | That collection is left alone |
| A collection was deleted in Channels | It isn't recreated; the group is flagged |
| The app hasn't been opened, or hasn't saved yet | Nothing happens until it has |

**⚙ Settings → Automatic Updates** sets the schedule (off, or every 15 minutes up to once a day) and lists recent
updates: what was added and where, what was saved, and anything not saved, with the reason. The header shows the
last and next update. A page left open reloads itself when an update changes something.

## Settings

- **Channels DVR:** the DVR's address (IP or hostname, port 8089). Takes effect immediately. Switching to a
  different DVR asks first.
- **Automatic Updates:** schedule and recent updates.
- **Auto-file new channels**, **Playlist groups become groups**, how stacked duplicates are recognized, and whether
  Unsorted is saved.
- **Compact columns**, and **Export / Import layout** (your groups, rules and choices as a file).
- **About:** the running version. **About…** shows the release or branch, commit and build date.
  **Copy diagnostics…** gives a summary for bug reports, without addresses, source names or channel names.

## Troubleshooting

- **"Can't reach DVR" / "No Channels DVR answered":** the message says what the address resolves to from the
  app's server and what happened with each address. Enter a different address on that screen or in ⚙ Settings →
  Channels DVR. In a container, use the DVR's LAN IP rather than `localhost`. If the DVR runs on the same server, try
  `host.containers.internal:8089` (Podman) or `host.docker.internal:8089` (Docker Desktop). A message about IPv6 means the name resolves to an IPv6 address the container can't
  use: enter the DVR's IPv4 address instead.
- **"The Channels DVR … isn't set up yet":** open the DVR in a browser and sign in to your Channels account.
- **"Couldn't load channels from …":** that source's channels keep their places and updates wait until it loads.
  Try **Reload channels** in the connection panel.
- **An update says a collection "was changed in Channels":** open the app and **Save to DVR**; the confirmation
  shows the difference.
- **An update says you have unsaved changes:** save or undo them in the app.
- **A playlist source's groups weren't read:** **Sources… → Advanced → Read a playlist file…**.
- **Few channels categorized by guide data:** the DVR's guide export can be cut short on very large lineups;
  playlist groups and names still work.
- **Undo a save:** **Collections… → Versions… → Restore** (see [Earlier versions](#earlier-versions)).
- **Report a problem:** ⚙ Settings → About → **Copy diagnostics…**, then
  [open an issue](https://github.com/orangator96/channels-lineup/issues/new/choose) and paste it.
"""

# ---------------------------------------------------------------- M3U support
ATTR_RE = re.compile(r'([A-Za-z0-9_-]+)="([^"]*)"')


def parse_m3u(text):
    """Return [{name, attrs}] for every #EXTINF entry."""
    out = []
    for line in text.splitlines():
        line = line.strip()
        if not line.upper().startswith("#EXTINF"):
            continue
        attrs = {k.lower(): v for k, v in ATTR_RE.findall(line)}
        rest = ATTR_RE.sub("", line)
        name = rest.split(",", 1)[1].strip() if "," in rest else ""
        out.append({
            "name": name or attrs.get("tvg-name", ""),
            "id": attrs.get("channel-id") or attrs.get("tvg-id") or "",
            "tvgId": attrs.get("tvg-id", ""),
            "number": attrs.get("channel-number") or attrs.get("tvg-chno") or "",
            "tvgName": attrs.get("tvg-name", ""),
            "station": attrs.get("tvc-guide-stationid", ""),
            "description": attrs.get("tvg-description") or attrs.get("tvc-guide-description") or "",
            "group": attrs.get("group-title", ""),
            "genres": ",".join(filter(None, [attrs.get("tvc-guide-genres", ""), attrs.get("tvc-guide-categories", ""),
                                             attrs.get("tvc-guide-tags", "")])),
        })
    return out


def _walk_strings(obj, key=""):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield from _walk_strings(v, k)
    elif isinstance(obj, list):
        for v in obj:
            yield from _walk_strings(v, key)
    elif isinstance(obj, str):
        yield key, obj


_ssl_ctx = None


def ssl_context():
    """A verifying SSL context that also works with python.org builds on macOS.

    Those builds ship without a certificate list until "Install Certificates.command" is run,
    so https requests fail with CERTIFICATE_VERIFY_FAILED. If Python's own store can't verify
    anything, load the trusted roots macOS itself uses (via the `security` tool). Verification
    stays on either way.
    """
    global _ssl_ctx
    if _ssl_ctx is not None:
        return _ssl_ctx
    import ssl
    ctx = ssl.create_default_context()
    if not ctx.get_ca_certs() and sys.platform == "darwin":
        try:
            import subprocess
            pem = ""
            for kc in ("/System/Library/Keychains/SystemRootCertificates.keychain", "/Library/Keychains/System.keychain"):
                r = subprocess.run(["security", "find-certificate", "-a", "-p", kc], capture_output=True, text=True, timeout=20)
                pem += r.stdout
            if "BEGIN CERTIFICATE" in pem:
                ctx = ssl.create_default_context(cadata=pem)
        except Exception:
            pass
    if not ctx.get_ca_certs():
        try:
            import certifi  # if installed
            ctx = ssl.create_default_context(cafile=certifi.where())
        except Exception:
            pass
    _ssl_ctx = ctx
    return ctx


class DvrNotSetUp(Exception):
    pass


def _urlopen(req, timeout):
    if isinstance(req, str):
        req = urllib.request.Request(req)
    if req.full_url.startswith("https:"):
        r = urllib.request.urlopen(req, timeout=timeout, context=ssl_context())
    else:
        r = urllib.request.urlopen(req, timeout=timeout)
    # a Channels DVR that hasn't been signed in to yet sends every API call to its welcome page
    if urllib.parse.urlsplit(r.geturl()).path.rstrip("/").endswith("/welcome") and "/welcome" not in req.full_url:
        r.close()
        base = req.full_url.split("/", 3)
        raise DvrNotSetUp(f"the Channels DVR at {'/'.join(base[:3])} isn't set up yet: open it in a browser and sign in to your Channels account first")
    return r


def _http_get(url, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": "ChannelsLineup/1.0", "Accept": "*/*"})
    with _urlopen(req, timeout) as r:
        return r.read().decode("utf-8", "replace")


def m3u_for_device(dvr, device_id):
    """Find the playlist behind an M3U source and parse it.

    Tries, in order: the source's saved config on the DVR (pasted text or URL),
    then the DVR's own M3U export of that source. Returns (entries, origin, notes).
    """
    notes = []
    name = device_id[4:] if device_id.upper().startswith("M3U-") else device_id
    configs = []
    try:
        configs.append(json.loads(_http_get(f"{dvr}/providers/m3u/sources/{urllib.parse.quote(name)}", 10)))
    except Exception as e:
        notes.append(f"source config: {e}")
        try:
            allsrc = json.loads(_http_get(f"{dvr}/providers/m3u/sources", 10))
            items = allsrc.values() if isinstance(allsrc, dict) else allsrc
            for it in items or []:
                if isinstance(it, dict) and name.lower() in json.dumps(it).lower():
                    configs.append(it)
        except Exception as e2:
            notes.append(f"source list: {e2}")
    for cfg in configs:
        strings = list(_walk_strings(cfg))
        for k, v in strings:                       # pasted playlist text
            if "#EXTINF" in v:
                entries = parse_m3u(v)
                if entries:
                    return entries, "pasted playlist in DVR source settings", notes
        for k, v in strings:                       # playlist URL
            if re.match(r"https?://", v) and (k.lower() in ("url", "source", "m3u", "playlist", "m3uurl")
                                              or re.search(r"\.m3u8?($|\?)|m3u|playlist", v, re.I)):
                try:
                    entries = parse_m3u(_http_get(v))
                    if entries:
                        return entries, "source playlist URL", notes
                except Exception as e:
                    notes.append(f"playlist URL: {e}")
        if not strings:
            notes.append("source config was empty")
    try:                                           # DVR's own export
        entries = parse_m3u(_http_get(f"{dvr}/devices/{urllib.parse.quote(device_id)}/channels.m3u"))
        if entries:
            return entries, "DVR export", notes
    except Exception as e:
        notes.append(f"DVR export: {e}")
    return [], None, notes


def reach_detail(url):
    """Why the DVR can't be reached, seen from this server: what its name resolves to here (in Docker that can
    differ from your computer) and what happened with each address. "" if that can't be worked out."""
    try:
        parts = urllib.parse.urlsplit(url)
        host, port = parts.hostname or "", parts.port or (443 if parts.scheme == "https" else 80)
        try:
            infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
        except socket.gaierror as e:
            return f"This server can't look up the name {host} ({e.strerror}). Try the DVR's IP address instead."
        seen, res = [], []
        for fam, _, _, _, sa in infos:
            if sa[0] in seen:
                continue
            seen.append(sa[0])
            try:
                with socket.socket(fam, socket.SOCK_STREAM) as so:
                    so.settimeout(3)
                    so.connect(sa)
                res.append(f"{sa[0]} accepts connections")
            except socket.timeout:
                res.append(f"{sa[0]} doesn't answer")
            except OSError as e:
                res.append(f"{sa[0]}: {(e.strerror or str(e)).lower()}")
        out = ("From this server, " + "; ".join(res)) if host in seen else f"From this server, {host} is " + "; ".join(res)
        if any(":" in a for a in seen) and any(":" in r.split(": ")[0] and ("unreachable" in r or "not supported" in r) for r in res):
            out += ". IPv6 doesn't work here, so use the DVR's IPv4 address"
        return out + "."
    except Exception:
        return ""


def log(msg):
    """One line in the container log (docker logs / Portainer → Logs)."""
    print(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}", flush=True)


def host_alias():
    """The name a container uses for the machine it runs on, if it's in one."""
    for name, marker in (("host.containers.internal", "/run/.containerenv"), ("host.docker.internal", "/.dockerenv")):
        if os.path.exists(marker):
            try:
                socket.getaddrinfo(name, None)
                return name
            except OSError:
                return ""
    return ""


def host_alias_url(url):
    alias = host_alias()
    if not alias:
        return ""
    p = urllib.parse.urlsplit(url)
    if not p.hostname or p.hostname == alias:
        return ""
    return urllib.parse.urlunsplit((p.scheme, alias + (f":{p.port}" if p.port else ""), p.path, p.query, p.fragment))


def bareaddr(url):
    return re.sub(r"^https?://", "", url or "")


def normalise_dvr(addr: str) -> str:
    addr = addr.strip().rstrip("/")
    if not addr.startswith(("http://", "https://")):
        addr = "http://" + addr
    host = addr.split("://", 1)[1]
    if ":" not in host.split("/")[0]:
        addr += ":8089"
    return addr


# ------------------------------------------------- Guide (Gracenote) profiling
_guide_cache = {"at": 0, "data": None}
_guide_lock = threading.Lock()


def _xmltv_time(t):
    # "20250116123000 -0500" -> epoch seconds (offset ignored is fine for durations)
    try:
        return time.mktime(time.strptime(t[:14], "%Y%m%d%H%M%S"))
    except Exception:
        return None


def _profiles_from_xmltv(text):
    root = ET.fromstring(text)
    chans = {}
    for ch in root.iter("channel"):
        cid = ch.get("id", "")
        keys = {cid} | {(d.text or "").strip() for d in ch.findall("display-name")}
        chans[cid] = {"keys": sorted(k for k in keys if k), "total": 0, "cats": {}, "langs": {}}
    for pr in root.iter("programme"):
        c = chans.get(pr.get("channel", ""))
        if c is None:
            continue
        a, b = _xmltv_time(pr.get("start", "")), _xmltv_time(pr.get("stop", ""))
        dur = (b - a) if a and b and b > a else 1800
        c["total"] += dur
        for cat in {(x.text or "").strip() for x in pr.findall("category")}:
            if cat:
                c["cats"][cat] = c["cats"].get(cat, 0) + dur
        t = pr.find("title")
        lang = (t.get("lang") if t is not None else None) or ""
        if lang:
            c["langs"][lang[:2]] = c["langs"].get(lang[:2], 0) + dur
    return [c for c in chans.values() if c["total"]]


def _profiles_from_json(data):
    out = []

    def visit(node):
        if isinstance(node, dict):
            airings = node.get("Airings") or node.get("airings")
            if isinstance(airings, list):
                ch = node.get("Channel") or node.get("channel") or {}
                keys = {str(ch.get(k)) for k in ("Number", "Station", "ChannelID", "ID", "Name", "CallSign", "Callsign")
                        if isinstance(ch, dict) and ch.get(k) not in (None, "")}
                prof = {"keys": sorted(keys), "total": 0, "cats": {}, "langs": {}}
                for a in airings:
                    if not isinstance(a, dict):
                        continue
                    dur = a.get("Duration") or 1800
                    try:
                        dur = float(dur)
                    except Exception:
                        dur = 1800
                    prof["total"] += dur
                    if not keys and a.get("Channel"):
                        prof["keys"] = [str(a.get("Channel"))]
                    for cat in set((a.get("Categories") or []) + (a.get("Genres") or [])):
                        prof["cats"][cat] = prof["cats"].get(cat, 0) + dur
                if prof["total"] and prof["keys"]:
                    out.append(prof)
                return
            for v in node.values():
                visit(v)
        elif isinstance(node, list):
            for v in node:
                visit(v)

    visit(data)
    return out


def guide_profiles(dvr, hours=24):
    """What each channel airs over the next `hours`, as seconds per category/genre."""
    with _guide_lock:
        if _guide_cache["data"] and time.time() - _guide_cache["at"] < 3600:
            return _guide_cache["data"]
        notes, profiles, origin = [], [], None
        try:
            profiles = _profiles_from_xmltv(_http_get(f"{dvr}/devices/ANY/guide/xmltv?duration={hours * 3600}", 120))
            origin = "xmltv"
        except Exception as e:
            notes.append(f"xmltv: {e}")
        if not profiles:
            try:
                profiles = _profiles_from_json(json.loads(_http_get(f"{dvr}/devices/ANY/guide?duration={hours * 3600}", 120)))
                origin = "json"
            except Exception as e:
                notes.append(f"json: {e}")
        data = {"profiles": profiles, "origin": origin, "hours": hours, "notes": notes}
        if profiles:
            _guide_cache.update(at=time.time(), data=data)
        return data


# ---------------------------------------------------------------- Background update
# A Python port of what the page does on load when channels have appeared or gone:
#   reconcile() → enforceDynamic() → placeNewArrivals() → fileLowerCopies() → save.
# Missing (removed) channels are left for the page to show; nothing is ever dropped from a collection
# except ended channels of dynamic (event) sources, exactly as the page does.

UNSORTED, EXCLUDED = "__unsorted", "__excluded"
TYPE_DEFAULT_NAMES = {"Locals": "Local Stations"}
STATE_FILE = os.path.join(DATA_DIR, "lineup_state.json")
_layout_lock = threading.RLock()     # guards channels_layout.json (page PUTs and the updater)
_run_lock = threading.Lock()         # one update at a time


# ---------------------------------------------------------------- Filing rules (the only copy)
# Channel-name rules, in priority order: first match wins (Entertainment last: it names networks).
TYPE_RULES = [
    ('News', re.compile(r"\b(news|cnn|hln|msnbc|cnbc|fox business|bloomberg|bbc|c-?span|newsmax|newsnation|weather|accuweather|abc news|cbs news|nbc news|sky news|al jazeera|euronews|france 24|dw|i24|cheddar|reuters|scripps news|livenow|court tv|nhk)(?![a-z])", re.I)),
    ('Sports', re.compile(r"\b(espn|sec network|acc ?n|big ten|btn|fs1|fs2|fox sports|nfl|nba|mlb|nhl|golf|tennis|bein|cbs sports|nbc sports|sportsnet|stadium|wwe|ufc|olympic|racing|motor ?trend|speed|outdoor channel|sportsman|fubo sports|pac-?12|longhorn|marquee|yes network|nesn|msg|bally|sny|root sports|redzone|willow|dazn|pga|fight|boxing|horse|tvg|fanduel)(?![a-z])", re.I)),
    ('Movies', re.compile(r"\b(hbo|cinemax|max|showtime|starz|encore|tcm|turner classic|amc|ifc|sundance|fxm|fx movie|movie|movies|cinema|mgm|epix|flix|hallmark movies|lifetime movie|lmn|retroplex|indieplex|sony movie|great american|reelz|film|grit)(?![a-z])", re.I)),
    ('Kids & Family', re.compile(r"\b(disney|nick|nickelodeon|nicktoons|teennick|cartoon|boomerang|pbs kids|universal kids|babyfirst|baby|kids|discovery family|toons|sprout|ryan|pocket\.?watch|lego|sesame|pok[eé]mon|duck ?tv)(?![a-z])", re.I)),
    ('Music', re.compile(r"\b(mtv|vh1|cmt|music|stingray|bet jams|revolt|axs|vevo|qello|qwest|radio|hits|country|jazz|classical|karaoke)(?![a-z])", re.I)),
    ('Documentary & Learning', re.compile(r"\b(discovery|history|nat ?geo|national geographic|science|smithsonian|animal planet|military|ahc|american heroes|investigation|id\b|curiosity|magellan|pbs|create|world channel|nasa|love nature|wild|documentar)", re.I)),
    ('Lifestyle', re.compile(r"\b(hgtv|food|cooking|travel|tlc|diy|magnolia|bravo|e!|lifetime|oxygen|own|we tv|wetv|hallmark|up tv|fyi|tastemade|bon app[eé]tit|home|garden|fashion|style|real ?estate|ion|qvc|hsn|shop)(?![a-z])", re.I)),
    ('Spanish', re.compile(r"\b(univision|telemundo|unimas|galavision|estrella|azteca|cnn en espa[ñn]ol|espn deportes|tudn|fox deportes|discovery en espa[ñn]ol|universo|canal|cine|novelas|latino|espa[ñn]ol|en vivo|pura|vix)(?![a-z])", re.I)),
    ('Religious', re.compile(r"\b(ewtn|tbn|daystar|church|gospel|god|faith|catholic|christian|bible|byu|inspiration|jewish|hillsong)(?![a-z])", re.I)),
    ('Classic TV', re.compile(r"\b(me ?tv|metv|antenna|cozi|decades|buzzr|catchy|retro|classic|tv land|heroes & icons|h&i|story television|rewind|start tv|movies!|charge|comet|laff|bounce|court tv mystery|ion mystery|dabl|gettv|circle)(?![a-z])", re.I)),
    ('Entertainment', re.compile(r"\b(usa|tnt|tbs|fx|fxx|syfy|a&e|paramount|comedy|e!|freeform|bet|vice|trutv|cw|abc|cbs|nbc|fox|mynetwork|pop|ovation|bravo|logo|reelz|game show|gsn|nat|adult swim|tv one|cleo)(?![a-z])", re.I)),
]
# Generic words that show up in M3U group-title / tvc-guide-genres values
GENRE_RULES = [
    ('Locals', re.compile(r"^(local|locals|antenna|ota|over the air|local channels|local stations)$", re.I)),
    ('News', re.compile(r"news|weather|politic|business|finance", re.I)),
    ('Sports', re.compile(r"sport|football|soccer|basketball|baseball|hockey|racing|fight|ppv|league", re.I)),
    ('Kids & Family', re.compile(r"kid|child|family|cartoon|anim|junior|teen", re.I)),
    ('Movies', re.compile(r"movie|film|cinema|premium", re.I)),
    ('Music', re.compile(r"music|radio|concert", re.I)),
    ('Documentary & Learning', re.compile(r"docu|science|nature|history|learn|educat|knowledge|discover", re.I)),
    ('Lifestyle', re.compile(r"lifestyle|food|cook|home|travel|reality|shopping|fashion|outdoor", re.I)),
    ('Spanish', re.compile(r"spanish|latino|latin|espa[ñn]ol|en espa|hispan", re.I)),
    ('Religious', re.compile(r"relig|faith|christian|gospel|church|spiritual", re.I)),
    ('Classic TV', re.compile(r"classic|retro|vintage|oldies|westerns?", re.I)),
    ('Entertainment', re.compile(r"entertain|comedy|drama|series|general|variety|crime|mystery|game show|tv shows?", re.I)),
]
# Gracenote guide categories/genres -> type
GUIDE_RULES = [
    ('Movies', re.compile(r"^(movie|feature film|tv movie|short film)$", re.I)),
    ('Sports', re.compile(r"sport", re.I)),
    ('News', re.compile(r"news|weather|public affairs|politic|business|consumer|law", re.I)),
    ('Kids & Family', re.compile(r"child|animated|anime|cartoon|kids|family", re.I)),
    ('Music', re.compile(r"music|concert", re.I)),
    ('Documentary & Learning', re.compile(r"documentary|science|nature|history|educational|biography|technology|animals|environment|military", re.I)),
    ('Lifestyle', re.compile(r"cooking|food|home|garden|travel|reality|shopping|fashion|auto|outdoor|fishing|hunting|house|how-to|health|fitness|exercise|parenting|self improvement", re.I)),
    ('Religious', re.compile(r"religio|spiritual", re.I)),
    ('Entertainment', re.compile(r"comedy|drama|sitcom|crime|mystery|suspense|action|adventure|game show|talk|soap|variety|horror|science fiction|fantasy|romance|western|thriller|awards|entertainment|standup", re.I)),
]
GUIDE_SKIP = re.compile(r"^(series|special|episode|paid programming|sports non-event|sports event|miniseries|theatre event)$", re.I)
# broadcast networks; digits may follow ("FOX28", "CBS12"), letters may not ("Foxtel", "Ionic")
NETWORK_RE = re.compile(r"\b(abc|cbs|nbc|fox|pbs|cw|my ?network ?tv|mntv|mytv|ion|telemundo|univision|unimas)(?![a-z])", re.I)
PALETTE = ["#4f8cff","#3ecf8e","#f5a524","#ef5b5b","#b67cff","#2fc6d6","#ff7ab6","#a3d35a","#ff9156","#8f9bb3","#5ad1a3","#e3c65b"]


def _jstr(v):
    """String(v) as JavaScript would write it."""
    if v is None:
        return ""
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


_NUM_RE = re.compile(r"\s*([+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)")


def num_val(n):
    m = _NUM_RE.match(_jstr(n))
    return float(m.group(1)) if m else 1e9


def _nat(s):
    return [int(p) if p.isdigit() else p for p in re.split(r"(\d+)", (s or "").casefold())]


def is_hdhr(dev):
    did, prov = str(dev.get("DeviceID") or ""), str(dev.get("Provider") or "").lower()
    if re.match(r"^[a-z]+-", did, re.I):
        return False
    if prov and not re.search(r"hdhr|hdhomerun|silicondust", prov):
        return False
    return bool(re.match(r"^[0-9a-f]{8}$", did, re.I) or re.search(r"hdhr|hdhomerun|silicondust", prov))


def is_m3u(dev):
    return bool(re.match(r"^m3u-", dev.get("DeviceID") or "", re.I) or re.search(r"m3u", dev.get("Provider") or "", re.I))


def _first(*vals):
    for v in vals:
        if v:
            return v
    return vals[-1] if vals else None


def norm_name(n):
    n = re.sub(r"\((east|west|pacific|hd)\)|\b(hd|hdtv|east|west)\b", "", str(n or "").lower())
    return re.sub(r"[^a-z0-9]+", "", n)


def first_group(g):
    return str(g or "").split(";")[0].strip()


def _new_id():
    import random
    return "g" + "".join(random.choice("0123456789abcdefghijklmnopqrstuvwxyz") for _ in range(7))


BACKUP_DIR = os.path.join(DATA_DIR, "backups")
BACKUPS_KEPT = 10


def _backup_file(slug):
    return os.path.join(BACKUP_DIR, re.sub(r"[^A-Za-z0-9_.-]", "_", slug) + ".json")


def read_backups(slug):
    try:
        with open(_backup_file(slug)) as f:
            return json.load(f)
    except Exception:
        return []


def backup_collection(slug, name, items):
    """Keep what a collection held before the app overwrites it (newest first, the last few per collection)."""
    items = [_jstr(x) for x in items or []]
    old = read_backups(slug)
    if old and old[0]["items"] == items:
        return
    os.makedirs(BACKUP_DIR, exist_ok=True)
    tmp = _backup_file(slug) + ".tmp"
    with open(tmp, "w") as f:
        json.dump(([{"at": time.time(), "name": name, "items": items}] + old)[:BACKUPS_KEPT], f)
    os.replace(tmp, _backup_file(slug))


def read_state():
    try:
        with open(STATE_FILE) as f:
            return json.load(f)
    except Exception:
        return {}


def write_state(st):
    tmp = STATE_FILE + ".tmp"
    with open(tmp, "w") as f:
        json.dump(st, f, indent=1)
    os.replace(tmp, STATE_FILE)


def read_layout():
    try:
        with open(LAYOUT_FILE) as f:
            return json.load(f)
    except Exception:
        return None


def write_layout(lay):
    """Write the layout, bumping its revision. Caller holds _layout_lock."""
    cur = read_layout() or {}
    lay["rev"] = int(cur.get("rev") or 0) + 1
    tmp = LAYOUT_FILE + ".tmp"
    with open(tmp, "w") as f:
        json.dump(lay, f)
    os.replace(tmp, LAYOUT_FILE)
    return lay["rev"]


def guide_summary(g):
    if not g or not g.get("total"):
        return ""
    cats = [(c, v) for c, v in (g.get("cats") or {}).items() if not GUIDE_SKIP.search(c) or re.search(r"sports", c, re.I)]
    cats.sort(key=lambda kv: (-kv[1], kv[0].lower()))
    return ", ".join(f"{round(100 * v / g['total'])}% {c}" for c, v in cats[:4])


class Snapshot:
    """Every channel on the DVR, with what's known about it: playlist groups, guide data and the category
    the rules give it. Built from the DVR on page load / Reload channels / a scheduled update; nothing in it
    is stored, so it can always be rebuilt."""

    def __init__(self, dvr):
        self.dvr = dvr
        self.guide_loaded = False
        self.guide_info = None
        self.m3u_summary = self.ref_summary = ""
        self.lock = threading.Lock()

    def get(self, path, timeout=30):
        return json.loads(_http_get(self.dvr + path, timeout) or "null")

    def load(self, layout):
        """Channels plus playlist categories (no guide data yet: see load_guide)."""
        L = layout or {}
        self._t0 = time.time()
        self.devices = self.get("/devices") or []
        self.prio = {d["DeviceID"]: i for i, d in enumerate(self.devices)}
        self.stack_found, self.priority_raw = None, {}
        try:
            st = self.get("/settings") or {}
            for k, v in st.items():
                m = re.match(r"^device\.priority\.(.+)$", k)
                if m:
                    try:
                        self.priority_raw[m.group(1)] = float(v)
                    except (TypeError, ValueError):
                        pass
            for k, v in st.items():
                if re.search(r"stack|merge_mode", k, re.I) and isinstance(v, str) and re.search(r"guide|program|number|channel", v, re.I):
                    self.stack_found = {"key": k, "value": "guide" if re.search(r"guide|program", v, re.I) else "number"}
                    break
        except Exception:
            pass
        prev_known = L.get("known") or []
        self.ch, self.hidden_uids, self.hidden_keys, self.offline = {}, set(), set(), {}
        lists = {}

        def fetch(did):
            try:
                lists[did] = self.get(f"/devices/{urllib.parse.quote(did)}/channels", 60)
            except Exception:
                lists[did] = None
        ts = [threading.Thread(target=fetch, args=(d["DeviceID"],)) for d in self.devices]
        [t.start() for t in ts]; [t.join() for t in ts]
        for dev in self.devices:
            did = dev["DeviceID"]
            lst = lists.get(did)
            if not isinstance(lst, list) or (not lst and any(u.startswith(did + "|") for u in prev_known)):
                self.offline[did] = dev.get("FriendlyName") or did
                continue
            hd = is_hdhr(dev)
            for chn in lst:
                cid = chn.get("ID") if chn.get("ID") is not None else chn.get("GuideNumber")
                uid = f"{did}|{_jstr(cid)}"
                gn, iid = chn.get("GuideNumber"), chn.get("ID")
                key = _jstr((gn if gn is not None else iid) if hd else (iid if iid is not None else gn))
                if chn.get("Hidden"):  # hidden on the DVR = treated as if it doesn't exist
                    self.hidden_uids.add(uid)
                    self.hidden_keys.update(_jstr(v) for v in (key, iid, gn) if v is not None)
                    continue
                self.ch[uid] = {
                    "uid": uid, "key": key, "altKeys": [_jstr(v) for v in (iid, gn) if v is not None],
                    "number": _jstr(gn), "raw": chn,
                    "name": _first(chn.get("GuideName"), chn.get("CallSign"), chn.get("Callsign"), chn.get("Name"), _jstr(iid)),
                    "callsign": chn.get("CallSign") or chn.get("Callsign") or "",
                    "logo": chn.get("Logo") or chn.get("LogoURL") or chn.get("Image") or "",
                    "hd": bool(chn.get("HD")), "favorite": bool(chn.get("Favorite")),
                    "categories": (lambda v: v if isinstance(v, list) else [v])(_first(chn.get("Categories"), chn.get("Tags"), chn.get("Genres"), [])),
                    "source": dev.get("FriendlyName") or dev.get("Provider") or did, "deviceId": did, "hdhr": hd,
                    "m3uGroup": _jstr(next((chn[k] for k in ("GroupTitle", "Group", "group", "group-title") if chn.get(k) is not None), "")),
                    "m3uGenres": "", "m3uDesc": "", "tvgId": "", "guide": None,
                }
                self.ch[uid]["normName"] = norm_name(self.ch[uid]["name"])  # what duplicate matching compares
        self.load_m3u()
        if L.get("refM3U"):
            self.load_ref(L["refM3U"])

    def apply_m3u(self, entries, scope, station_only=False):
        idx = {}

        def put(k, e):
            if k and not k.endswith(":") and k not in idx:
                idx[k] = e
        for e in entries:
            put("st:" + (e.get("station") or ""), e); put("id:" + e["id"].lower(), e); put("id:" + e["tvgId"].lower(), e)
            put("num:" + e["number"], e); put("name:" + e["name"].lower(), e); put("name:" + e["tvgName"].lower(), e)
        get = lambda k: None if k.endswith(":") else idx.get(k)
        matched = with_group = 0
        for c in self.ch.values():
            if not scope(c):
                continue
            r = c["raw"]
            e = get("st:" + _jstr(r.get("Station")))
            if not station_only:
                e = e or get("id:" + _jstr(r.get("ID")).lower()) or get("id:" + _jstr(r.get("Station")).lower()) \
                    or get("num:" + c["number"]) or get("name:" + c["name"].lower()) or get("name:" + c["callsign"].lower())
            if not e:
                continue
            matched += 1
            if e.get("group"):
                c["m3uGroup"] = e["group"]
            if e.get("tvgId") and not station_only:
                c["tvgId"] = e["tvgId"]
            if e.get("description") and not c["m3uDesc"]:
                c["m3uDesc"] = e["description"]
            if e.get("genres"):
                c["m3uGenres"] = e["genres"]
            if c["m3uGroup"] or c["m3uGenres"]:
                with_group += 1
        return matched, with_group

    def load_m3u(self):
        devs = [d for d in self.devices if is_m3u(d)]
        res = {}

        def fetch(did):
            try:
                res[did] = m3u_for_device(self.dvr, did)[0]
            except Exception:
                res[did] = []
        ts = [threading.Thread(target=fetch, args=(d["DeviceID"],)) for d in devs]
        [t.start() for t in ts]; [t.join() for t in ts]
        with_group, misses = 0, []
        for d in devs:
            did, entries = d["DeviceID"], res.get(d["DeviceID"]) or []
            if not entries:
                misses.append(d.get("FriendlyName") or did)
                continue
            with_group += self.apply_m3u(entries, lambda c: c["deviceId"] == did)[1]
            # same Gracenote station on another source (e.g. native TVE) → borrow the category
            self.apply_m3u([e for e in entries if e.get("station")],
                           lambda c: not c["hdhr"] and c["deviceId"] != did and not c["m3uGroup"] and not c["m3uGenres"], True)
        self.m3u_summary = (f"Read M3U groups for {with_group} channel{'' if with_group == 1 else 's'}" if devs else "") + \
            (f" · couldn't read: {', '.join(misses)}" if misses else "")
        self.m3u_misses = misses
        log(f"Read {len(self.ch)} channels from {len(self.devices)} sources in {(time.time() - getattr(self, '_t0', time.time())) * 1000:.0f} ms"
            + (f"; offline: {', '.join(self.offline.values())}" if self.offline else "")
            + (f"; {self.m3u_summary}" if self.m3u_summary else "")
            + (f"; stacking: {self.stack_found['value']} ({self.stack_found['key']})" if self.stack_found else "; stacking setting not found on the DVR"))

    def load_ref(self, url):
        """A category playlist (e.g. a FastChannels feed): labels channels that have no group yet, by Gracenote ID, then name."""
        try:
            entries = parse_m3u(_http_get(url, 60))
        except Exception as e:
            self.ref_summary = ""
            self.ref_error = f"{type(e).__name__}: {e}"
            return False
        scope = lambda c: not c["hdhr"] and not c["m3uGroup"] and not c["m3uGenres"]
        by_st = self.apply_m3u([e for e in entries if e.get("station")], scope, True)[1]
        by_name = self.apply_m3u([dict(e, id="", tvgId="", number="", station="") for e in entries], scope)[1]
        self.ref_summary = f"Category playlist: labelled {by_st} channels by Gracenote ID, {by_name} by name"
        self.ref_error = None
        return True

    def import_m3u(self, entries):
        """Playlist file read in the page (Sources… → Advanced): groups for non-antenna channels."""
        return self.apply_m3u(entries, lambda c: not c["hdhr"])

    def load_guide(self, refresh=False):
        """Profile every channel from the DVR's Gracenote guide data (what it airs over the next 24h)."""
        with self.lock:
            if self.guide_loaded and not refresh:
                return self.guide_info
            try:
                if refresh:
                    _guide_cache["at"] = 0
                t0 = time.time()
                r = guide_profiles(self.dvr)
                profiles = r.get("profiles") or []
                log(f"Guide data: {len(profiles)} stations read in {(time.time() - t0) * 1000:.0f} ms"
                    + (f" ({'; '.join(map(str, r.get('notes') or []))[:300]})" if not profiles else ""))
            except Exception as e:
                profiles, r = [], {"notes": [str(e)]}
                log(f"Guide data couldn't be read: {type(e).__name__}: {e}")
            idx = {}
            for p in profiles:
                for k in p["keys"]:
                    kk = str(k).lower()
                    if kk and kk not in idx:
                        idx[kk] = p
            best = {}
            for c in self.ch.values():
                rr = c["raw"]
                c["guide"] = next((idx[_jstr(v).lower()] for v in (rr.get("Station"), rr.get("ID"), c["number"], c["callsign"], c["name"])
                                   if v is not None and v != "" and _jstr(v).lower() in idx), None)
                st = rr.get("Station")
                if st and c["guide"] and (st not in best or c["guide"]["total"] > best[st]["total"]):
                    best[st] = c["guide"]
            n = 0
            for c in self.ch.values():
                st = c["raw"].get("Station")
                if st and st in best:  # same Gracenote ID = same schedule: use the most complete listing
                    c["guide"] = best[st]
                n += bool(c["guide"])
            self.guide_loaded = True
            self.guide_info = {"available": bool(profiles), "withListings": n, "notes": r.get("notes") or []}
            return self.guide_info

    def channel_json(self, c):
        out = {k: v for k, v in c.items() if k not in ("stackOf",)}
        out["guideSummary"] = guide_summary(c.get("guide"))
        return out

    DERIVED = ("m3uGroup", "m3uGenres", "m3uDesc", "tvgId", "guide")

    def derived_json(self):
        """What changes when playlists or guide data are (re)read: per channel."""
        return {u: dict({k: c.get(k) for k in self.DERIVED}, guideSummary=guide_summary(c.get("guide"))) for u, c in self.ch.items()}

    def to_json(self):
        return {"devices": self.devices, "priorityRaw": self.priority_raw, "stackFound": self.stack_found,
                "offline": self.offline, "hiddenUids": sorted(self.hidden_uids), "hiddenKeys": sorted(self.hidden_keys),
                "m3uSummary": self.m3u_summary, "m3uMisses": getattr(self, "m3u_misses", []), "refSummary": self.ref_summary,
                "refError": getattr(self, "ref_error", None), "guideLoaded": self.guide_loaded, "guide": self.guide_info,
                "channels": [self.channel_json(c) for c in self.ch.values()]}


_snapshot = {"snap": None}
_snapshot_lock = threading.Lock()


def current_snapshot(dvr, reload=False):
    """The shared snapshot the page works from; rebuilt on request (page load, Reload channels)."""
    with _snapshot_lock:
        if reload or _snapshot["snap"] is None:
            s = Snapshot(dvr)
            s.load(read_layout())
            _snapshot["snap"] = s
        return _snapshot["snap"]



def better_key(c, prio):
    """Which copy of a channel is best: highest-priority source (the DVR's source order), then favorite, HD, lower number."""
    return (prio.get(c["deviceId"], 9999), -int(bool(c["favorite"])), -int(bool(c["hd"])), num_val(c["number"]))


def analyze_dups(ch, prio, L, stack_found=None):
    """Stacks and duplicate sets over the live channels.
    Stacks: copies on different sources that Channels merges into one guide entry ("Stack Duplicates"): by
    channel number (same number, not two different Gracenote stations) or by guide data (same Gracenote ID).
    The best copy represents the stack; the others follow it and are never offered as duplicates.
    Duplicates: union-find over shared keys (Gracenote station, tvg-id, normalized name), strongest first;
    two sets with different station IDs are never merged (two CBS affiliates are different channels).
    Returns {"stackOf": {uid: rep}, "stackN": {uid: n}, "sets": [{"uids": [best first...], "keeper": uid}]}."""
    L = L or {}
    excl, dyn = set(L.get("excludedSources") or []), L.get("dynamicSources") or {}
    mode = L.get("stackBy") or stack_found or "number"
    live = [c for c in ch.values() if c["deviceId"] not in excl and c["deviceId"] not in dyn]
    bk = lambda c: better_key(c, prio)
    stack_of, stack_n, groups = {}, {}, {}
    for c in live:
        st = _jstr(c["raw"].get("Station")) if c["raw"].get("Station") else ""
        key = ("g:" + st if st else None) if mode == "guide" else ("n:" + _jstr(c["number"]) if _jstr(c["number"]) else None)
        if key:
            groups.setdefault(key, []).append(c)
    for lst in groups.values():
        if len({c["deviceId"] for c in lst}) < 2:
            continue
        if mode == "number" and len({c["raw"].get("Station") for c in lst if c["raw"].get("Station")}) > 1:
            continue  # same number, different stations
        lst.sort(key=bk)
        for c in lst:
            stack_n[c["uid"]] = len(lst)
            if c is not lst[0]:
                stack_of[c["uid"]] = lst[0]["uid"]
    not_dup = set(L.get("notDup") or [])
    live = [c for c in live if c["uid"] not in not_dup and c["uid"] not in stack_of]
    parent = {c["uid"]: c["uid"] for c in live}
    stations = {c["uid"]: ({_jstr(c["raw"]["Station"])} if c["raw"].get("Station") else set()) for c in live}

    def find(u):
        while parent[u] != u:
            parent[u] = parent[parent[u]]
            u = parent[u]
        return u

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra == rb:
            return True
        sa, sb = stations[ra], stations[rb]
        if sa and sb and not (sa & sb):
            return False  # conflicting station IDs
        parent[rb] = ra
        sa |= sb
        return True

    def keys(c):
        out = []
        if c["raw"].get("Station"):
            out.append("st:" + _jstr(c["raw"]["Station"]))
        if c.get("tvgId"):
            out.append("tv:" + c["tvgId"].lower())
        if norm_name(c["name"]):
            out.append("nm:" + norm_name(c["name"]))
        return out
    by_key = {}
    for prefix in ("st:", "tv:", "nm:"):  # strongest evidence first, so station matches form before names bridge them
        for c in live:
            for k in keys(c):
                if not k.startswith(prefix):
                    continue
                prev = by_key.setdefault(k, [])
                # no station ID, and the name matches several different stations: ambiguous, don't guess
                distinct = {",".join(sorted(stations[find(o)])) for o in prev} - {""}
                if prefix != "st:" and not c["raw"].get("Station") and len(distinct) > 1:
                    prev.append(c["uid"]); continue
                for o in prev:
                    if union(c["uid"], o):
                        break  # join the first compatible match only
                prev.append(c["uid"])
    sets = {}
    for c in live:
        sets.setdefault(find(c["uid"]), []).append(c)
    keep = set(L.get("dupKeep") or [])
    out = []
    for lst in sets.values():
        if len({c["deviceId"] for c in lst}) < 2:
            continue  # only across different sources
        lst.sort(key=bk)
        uids = [c["uid"] for c in lst]
        out.append({"uids": uids, "keeper": next((u for u in uids if u in keep), uids[0])})
    return {"stackOf": stack_of, "stackN": stack_n, "sets": out}


DEFAULT_GROUPS = ["Locals", "News", "Sports", "Entertainment", "Movies", "Kids & Family", "Documentary & Learning",
                  "Lifestyle", "Classic TV", "Music", "Spanish", "Religious"]


def new_layout():
    groups = [{"id": _new_id(), "name": TYPE_DEFAULT_NAMES.get(n, n), "color": PALETTE[i % len(PALETTE)]} for i, n in enumerate(DEFAULT_GROUPS)]
    return {"groups": groups, "members": {}, "collection": None, "includeUnsorted": True,
            "typeGroups": {n: groups[i]["id"] for i, n in enumerate(DEFAULT_GROUPS)}}


def coll_name(c):
    return c.get("name") or c.get("title") or c.get("slug")


class Lineup:
    """Your groups (the layout) applied to the DVR's channels (a Snapshot). Everything that changes the layout by
    rule lives here, used by both the page (through /local/engine/...) and the scheduled update:
    new and missing channels, event sources, filing, duplicates, sorting, and what gets saved where.
    Channels in self.ch include missing ones (in the layout but not on the DVR), shaped like the page's."""

    def __init__(self, snap, L=None):
        self.snap, self.dvr = snap, snap.dvr
        self.L = L if L and L.get("groups") else new_layout()
        self.L.setdefault("members", {})
        for c in (self.L.get("dynamicSources") or {}).values():  # older layouts kept this on the source
            g = next((g for g in self.L["groups"] if g["id"] == c.get("group")), None)
            if g and not g.get("saveTo"):
                g["saveTo"] = "main" if c.get("saveTo") == "main" else "own"
                if c.get("collSlug"):
                    g["collSlug"], g["collName"] = c["collSlug"], c.get("collName")
            for k in ("saveTo", "collSlug", "collName"):
                c.pop(k, None)
        self.devices, self.prio, self.hidden_uids = snap.devices, snap.prio, snap.hidden_uids
        seed_layout_rules(self.L)
        self.stack_found = (snap.stack_found or {}).get("value")
        self.ch = dict(snap.ch)
        self.rules = Rules(self.L, self.devices)
        self.rules.vague = self.vague_groups()
        self.missing = {}
        self.key_override = {}
        self.collections = None
        self.log = {"new": [], "gone": [], "removed": [], "saved": [], "skipped": [], "notes": []}
        self.notices = {}

    def add_missing(self, uid, k, reason):
        dev = uid[:uid.index("|")]
        d = next((d for d in self.devices if d["DeviceID"] == dev), None)
        c = {"uid": uid, "key": _jstr(k.get("key") if k.get("key") is not None else uid[uid.index("|") + 1:]), "altKeys": [],
             "number": _jstr(k.get("number")), "name": k.get("name") or uid[uid.index("|") + 1:], "callsign": "", "logo": k.get("logo") or "",
             "hidden": False, "categories": [], "source": (d.get("FriendlyName") or dev) if d else (k.get("source") or dev),
             "deviceId": dev, "hdhr": bool(k.get("hdhr")), "raw": {}, "m3uGroup": "", "m3uGenres": "", "missing": True, "reason": reason,
             "favorite": False, "hd": False}
        self.ch[uid] = self.missing[uid] = c

    def reconcile(self):
        """New channels → Unsorted (flagged), vanished ones stay in place marked missing (ended event-source
        channels are forgotten), the snapshot of known channels is updated."""
        L, sn = self.L, self.snap
        first_run = not isinstance(L.get("known"), list)
        known = set(L.get("known") or [])
        info = L.get("knownInfo") or {}
        offline = sn.offline
        self.offline_kept, self.removed = 0, []
        dropped = L.setdefault("droppedKeys", [])
        for u in L.get("known") or []:
            if u in self.ch or u in self.hidden_uids:
                continue
            dev = u[:u.index("|")] if "|" in u else u
            if self.dyn_cfg(dev) and dev not in offline:  # ended event: forget it, ignore its key if still in a collection
                k = info.get(u, {}).get("key")
                if k is not None and _jstr(k) not in dropped:
                    dropped.append(_jstr(k))
                self.log["gone"].append({"uid": u, "name": info.get(u, {}).get("name", u), "source": info.get(u, {}).get("source", "")})
                continue
            was_missing = bool(info.get(u, {}).get("missing"))
            self.add_missing(u, info.get(u) or {}, "source didn't load" if dev in offline else (info.get(u, {}).get("reason") or "no longer on the DVR"))
            if dev in offline:
                self.offline_kept += 1
            elif not was_missing:
                self.removed.append(u)
        L["pendingNew"] = [u for u in (L.get("pendingNew") or []) if u in self.ch and not self.dyn_cfg(u.split("|")[0])]
        seen, all_g = set(), [UNSORTED, EXCLUDED] + [g["id"] for g in L["groups"]]
        for gid in list(L["members"]):
            if gid not in all_g:
                del L["members"][gid]
        for gid in all_g:
            out = []
            for u in L["members"].get(gid) or []:
                if u in self.ch and u not in seen:
                    seen.add(u); out.append(u)
            L["members"][gid] = out
        self.just_arrived = []
        for u, c in self.ch.items():
            if u not in seen:
                L["members"][UNSORTED].append(u)
                if not first_run and u not in known and not self.dyn_cfg(c["deviceId"]):
                    self.just_arrived.append(u)
        live_keys = {_jstr(c["key"]) for c in self.ch.values() if not c.get("missing")}
        L["droppedKeys"] = [k for k in dropped if k not in live_keys][-1000:]
        self.enforce_dynamic()
        for u in self.just_arrived:
            if u not in L["pendingNew"]:
                L["pendingNew"].append(u)
        self.removed_names = [info.get(u, {}).get("name") or (L.get("knownNames") or {}).get(u) or u.split("|")[-1] for u in self.removed]
        for u, nm in zip(self.removed, self.removed_names):
            self.log["removed"].append({"uid": u, "name": nm, "source": info.get(u, {}).get("source", "")})
        self.snapshot_known()
        L.pop("knownNames", None)
        self.sort_list(UNSORTED, "number")

    def snapshot_known(self):
        self.L["known"] = list(self.ch)
        self.L["knownInfo"] = {u: dict({"name": c["name"], "number": c["number"], "key": c["key"], "hdhr": c["hdhr"], "logo": c["logo"],
                                        "source": c["source"]}, **({"missing": True, "reason": c["reason"]} if c.get("missing") else {}))
                               for u, c in self.ch.items()}

    def vague_groups(self):
        """Playlist group titles shared by every channel of a source (5 or more): a label like "HD", not a category."""
        by_dev = {}
        for c in self.ch.values():
            if not c.get("missing"):
                by_dev.setdefault(c["deviceId"], []).append(c.get("m3uGroup") or "")
        return {(d, gs[0]) for d, gs in by_dev.items() if len(gs) >= 5 and gs[0] and all(g == gs[0] for g in gs)}

    def enforce_dynamic(self):
        """Each dynamic (event) source: its group exists, its channels are in it, sorted."""
        L = self.L
        for dev, cfg in (L.get("dynamicSources") or {}).items():
            g = next((g for g in L["groups"] if g["id"] == cfg.get("group")), None)
            if not g:
                g = self.ensure_group(cfg.get("groupName") or next((d.get("FriendlyName") or dev for d in self.devices if d["DeviceID"] == dev), dev))
                cfg["group"] = g["id"]
            cfg["groupName"] = g["name"]
            target, excl = self.members(g["id"]), set(self.members(EXCLUDED))
            mine = [u for u, c in self.ch.items() if c["deviceId"] == dev and not c.get("hidden")]
            elsewhere = [u for u in mine if u not in target and u not in excl]
            if elsewhere:
                self.move(elsewhere, g["id"])
            self.sort_list(g["id"], cfg.get("sort") or "number")

    def load_collections(self):
        if self.collections is None:
            c = self.get("/dvr/collections/channels")
            self.collections = c if isinstance(c, list) else []
        return self.collections

    def main_collection(self):
        L, colls = self.L, self.load_collections()
        main = next((c for c in colls if c.get("slug") == L.get("collection")), None)
        if not main and L.get("collectionName"):
            same = [c for c in colls if coll_name(c) == L["collectionName"]]
            main = same[0] if len(same) == 1 else None
        return main

    def match_collection(self):
        """Match the main collection's items back to channels, remembering the exact item string each one uses
        (so saving keeps the DVR's identifiers). Items not on the DVR are kept, as missing channels."""
        main = self.main_collection()
        by_key, by_alt = {}, {}
        for u, c in self.ch.items():
            by_key.setdefault(_jstr(c["key"]), u)
            for a in c.get("altKeys") or []:
                by_alt.setdefault(a, u)
        self.key_override, rank, added = {}, {}, False
        dropped, hidden_keys = set(self.L.get("droppedKeys") or []), self.snap.hidden_keys
        for i, k in enumerate((main or {}).get("items") or []):
            k = _jstr(k)
            u = by_key.get(k) or by_alt.get(k)
            if not u and (k in dropped or k in hidden_keys):
                continue  # an ended event (next save drops it) / hidden on the DVR
            if not u:
                u = f"missing|{k}"
                if u not in self.ch:
                    self.add_missing(u, {"key": k, "name": k, "source": "unknown source"}, "in this collection but not on the DVR")
                    added = True
                by_key[k] = u
            if u not in rank:
                rank[u], self.key_override[u] = i, k
        if added:
            placed = {u for l in self.L["members"].values() for u in l}
            for u in self.ch:
                if u.startswith("missing|") and u not in placed:
                    self.members(UNSORTED).append(u)
            self.snapshot_known()
        return rank

    def reconcile_managed(self):
        """Separate collections: relink renamed ones, flag deleted ones (never recreated silently)."""
        colls, flagged = self.load_collections(), []
        for g in self.L["groups"]:
            if not g.get("collSlug") or g.get("collState") == "deleted":
                continue
            same = next((c for c in colls if c.get("slug") == g["collSlug"]), None)
            if same:
                g["collName"] = coll_name(same); continue
            by_name = [c for c in colls if coll_name(c) == g.get("collName")]
            if len(by_name) == 1:
                g["collSlug"] = by_name[0]["slug"]; continue
            g["collState"] = "deleted"; flagged.append(g.get("collName") or g["name"])
        if flagged:
            self.notices["deleted"] = flagged
        return flagged

    def attach(self):
        """Bring back the missing channels the layout knows about, without changing anything (for page operations)."""
        info = self.L.get("knownInfo") or {}
        for u in self.L.get("known") or []:
            if u not in self.ch and u not in self.hidden_uids and "|" in u:
                self.add_missing(u, info.get(u) or {}, info.get(u, {}).get("reason") or "no longer on the DVR")
        return self

    def open(self):
        """What the page does on load, minus filing (which waits for guide data): see file_new."""
        self.reconcile()
        self.reconcile_managed()
        self.match_collection()
        return self

    # --- where the rules put a channel
    def guess(self, c, as_is=False):
        return self.rules.guess(c, as_is)

    def target_gid(self, t):
        """The group a rule's target is (None if it names a group that doesn't exist yet)."""
        if "gid" in t:
            return t["gid"] if any(g["id"] == t["gid"] for g in self.L["groups"]) else None
        want = t["name"].lower()
        return next((g["id"] for g in self.L["groups"] if g["name"].lower() == want), None)

    def target_label(self, t):
        gid = self.target_gid(t)
        return self.group_label(gid) if gid else f"{t.get('name', '?')} (new group)"

    def target_group(self, t):
        gid = self.target_gid(t)
        return next(g for g in self.L["groups"] if g["id"] == gid) if gid else self.ensure_group(t["name"])

    def guesses_json(self, as_is=False):
        out = {}
        for u, c in self.snap.ch.items():
            r = self.guess(c, as_is)
            if r:
                out[u] = {"to": self.target_gid(r[0]), "label": self.target_label(r[0]), "why": r[1]}
        return out

    def guide_json(self):
        out = {}
        for u, c in self.snap.ch.items():
            gt = self.rules.guide_type(c)
            if gt:
                out[u] = {"type": self.group_label(gt["gid"]), "share": gt["share"]}
        return out

    def file_new(self, uids, auto=None):
        """File channels that just arrived (still in Unsorted) by the rules, then set lower-priority copies aside."""
        L = self.L
        auto = L.get("autoNew") is not False if auto is None else auto
        arrived = [u for u in uids if u in self.members(UNSORTED)]
        for u in arrived:
            c = self.ch[u]
            self.log["new"].append({"uid": u, "name": c["name"], "source": c["source"], "group": "Unsorted", "why": ""})
        placed = 0
        if not auto or not arrived:
            return placed
        todo = [u for u in arrived if not self.src_off(self.ch[u]) and not self.dyn_cfg(self.ch[u]["deviceId"])]
        if todo and not all(self.ch[u]["m3uGroup"] or self.ch[u]["m3uGenres"] for u in todo):
            self.snap.load_guide()  # some have no playlist category: guide data helps
        for u in todo:
            c = self.ch[u]
            r = self.guess(c)
            if not r:
                continue
            g = self.target_group(r[0])
            self.insert_by_number(u, g["id"])
            placed += 1
            for x in self.log["new"]:
                if x["uid"] == u:
                    x.update(group=g["name"], why=r[1])
        self.file_lower_copies(arrived)
        return placed

    def insert_by_number(self, uid, gid):
        """Move into a group; if the group is in channel-number order, at its place in that order."""
        l = self.members(gid)
        nv = self.__dict__.setdefault("_nv", {})  # channel numbers as numbers, worked out once per operation
        num = lambda x: nv[x] if x in nv else nv.setdefault(x, num_val(self.number_of(x)))
        nums = [num(x) for x in l]
        before = None
        if all(nums[i - 1] <= nums[i] for i in range(1, len(nums))):
            mine = num(uid)
            before = next((x for x, v in zip(l, nums) if v > mine), None)
        self.move([uid], gid, before)

    # --- editing rules
    def set_group_rules(self, gid, rules, settings=None):
        """Replace one group's rules (from the Rules… editor)."""
        others = [r for r in self.L.get("rules") or [] if r.get("group") != gid]
        mine = []
        for r in rules or []:
            r = {k: v for k, v in r.items() if not k.startswith("_") and k != "newerDefault"}
            if r.get("kind") not in RULE_KINDS:
                continue
            r["group"] = gid
            r.setdefault("id", _new_id())
            s = SEED_BY_KEY.get(r.get("default") or "")
            if s:
                r["edited"] = [r.get("mode"), list(r.get("terms") or []), r.get("antenna", True), r.get("outright", False)] != \
                    [s["mode"], s["terms"], s.get("antenna", True), s.get("outright", False)]
            mine.append(r)
        self.L["rules"] = others + mine
        for k in ("antennaGroup", "playlistGroups"):
            if settings and k in settings:
                self.L[k] = settings[k]
        seed_layout_rules(self.L)
        self.rules = Rules(self.L, self.devices)
        self.rules.vague = self.vague_groups()

    def rule_moves(self, old):
        """Channels whose destination changed because the rules changed, as suggestions (same shape as propose)."""
        self.mark_dups()
        key = lambda r: json.dumps(r[0], sort_keys=True) if r else None
        out = []
        for gid in [UNSORTED] + [g["id"] for g in self.L["groups"]]:
            for u in list(self.L["members"].get(gid) or []):
                c = self.snap.ch.get(u)
                if not c or self.dyn_cfg(c["deviceId"]) or self.src_off(c) or c.get("stackOf"):
                    continue
                lst = self.dup_set.get(u)
                if lst and self.keeper_of(lst) is not c:
                    continue  # a lower copy of a duplicate stays where it is
                before, now = old.guess(c), self.rules.guess(c)
                if not now or key(before) == key(now):
                    continue
                to = self.target_gid(now[0])
                if to == gid:
                    continue
                out.append({"uid": u, "from": gid, "key": to or "new:" + now[0]["name"], "to": self.target_label(now[0]),
                            "why": now[1], "do": {"target": now[0]}})
        return out

    def rule_matches(self, gid):
        return [c["name"] for c in self.snap.ch.values() if (r := self.guess(c)) and self.target_gid(r[0]) == gid]

    # --- duplicates: which copy stays
    def keeper_of(self, lst):
        keep = set(self.L.get("dupKeep") or [])
        return next((c for c in lst if c["uid"] in keep), lst[0])

    def locate(self, uid):
        for g, l in self.L["members"].items():
            if uid in l:
                return g, l.index(uid)
        return UNSORTED, -1

    def apply_dup_set(self, lst, keeper):
        """Keep one copy in the lineup and move the others to Excluded; the keeper takes the best existing spot."""
        moved_map = self.L.setdefault("dupMoved", {})
        in_lineup = lambda c: self.locate(c["uid"])[0] != EXCLUDED
        others = [c for c in lst if c is not keeper]
        if not in_lineup(keeper):
            spot = next((c for c in others if in_lineup(c)), None)
            if spot:
                for l in self.L["members"].values():
                    if keeper["uid"] in l:
                        l.remove(keeper["uid"])
                g, i = self.locate(spot["uid"])
                self.L["members"][g].insert(i, keeper["uid"])
        moved_map.pop(keeper["uid"], None)
        moved = [c for c in others if in_lineup(c)]
        if moved:
            self.move([c["uid"] for c in moved], EXCLUDED)
        for c in others:
            if self.locate(c["uid"])[0] == EXCLUDED:
                moved_map[c["uid"]] = keeper["uid"]
        return len(moved)

    def keep_copy(self, uid):
        """Keep this copy of a duplicated channel (dup dialog → Keep this one)."""
        self.mark_dups()
        lst = self.dup_set.get(uid)
        if not lst:
            return 0
        self.L["dupKeep"] = [u for u in (self.L.get("dupKeep") or []) if u not in {c["uid"] for c in lst}] + [uid]
        return self.apply_dup_set(lst, self.ch[uid])

    # --- proposals: the rules suggest, you confirm (layout.declined[uid] = the suggestion you unticked)
    def group_label(self, gid):
        return {EXCLUDED: "Excluded", UNSORTED: "Unsorted"}.get(gid) or next((g["name"] for g in self.L["groups"] if g["id"] == gid), "?")

    def propose(self, uids, as_is=False):
        """Where the rules would put each of these channels, if that's somewhere else."""
        self.mark_dups()
        out = []
        for u in uids:
            c = self.ch.get(u)
            if not c or c.get("missing") or self.dyn_cfg(c["deviceId"]) or self.src_off(c) or c.get("stackOf"):
                continue
            frm, lst = self.group_of(u), self.dup_set.get(u)
            if lst:
                k = self.keeper_of(lst)
                if k is not c and frm != EXCLUDED:
                    out.append({"uid": u, "from": frm, "key": EXCLUDED, "to": "Excluded", "why": f"duplicate of {k['source']}'s copy (higher priority)",
                                "do": {"exclude": k["uid"]}})
                    continue
                if k is not c:
                    continue
            r = self.guess(c, as_is)
            if not r:
                continue
            gid = self.target_gid(r[0])
            if gid == frm:
                continue
            out.append({"uid": u, "from": frm, "key": gid or "new:" + r[0]["name"], "to": self.target_label(r[0]), "why": r[1], "do": {"target": r[0]}})
        return out

    def propose_dups(self):
        """Resolve duplicates: keep the copy from the highest-priority source, exclude the others."""
        self.mark_dups()
        out, seen = [], set()
        for lst in self.dup_set.values():
            if id(lst) in seen:
                continue
            seen.add(id(lst))
            k = self.keeper_of(lst)
            for c in lst:
                if c is not k and self.group_of(c["uid"]) != EXCLUDED:
                    why = f"keep {k['source']}'s copy ({k['number']}) instead" + (", which takes this one's place" if self.group_of(k["uid"]) == EXCLUDED else "")
                    out.append({"uid": c["uid"], "from": self.group_of(c["uid"]), "key": EXCLUDED, "to": "Excluded", "why": why,
                                "do": {"dupset": [x["uid"] for x in lst], "keeper": k["uid"]}})
        return out

    def apply(self, ticked, unticked):
        """Apply the suggestions left ticked; remember the unticked ones so they come back unticked."""
        dec = self.L.setdefault("declined", {})
        for it in ticked:
            u, do = it["uid"], it.get("do") or {}
            if u not in self.ch:
                continue
            if "target" in do:
                self.insert_by_number(u, self.target_group(do["target"])["id"])
            elif "exclude" in do:
                self.move([u], EXCLUDED)
                self.L.setdefault("dupMoved", {})[u] = do["exclude"]
            elif "dupset" in do:
                lst = [self.ch[x] for x in do["dupset"] if x in self.ch]
                k = self.ch.get(do["keeper"])
                if k and lst:
                    self.apply_dup_set(lst, k)
                    self.L["dupKeep"] = [x for x in (self.L.get("dupKeep") or []) if x not in do["dupset"]] + [k["uid"]]
            dec.pop(u, None)
        for it in unticked:
            dec[it["uid"]] = it["key"]
        return len(ticked)

    def file_selected(self, uids):
        """“File these for me”: run the rules on just these channels (an explicit action, so no preview)."""
        moved, none = [], []
        for u in uids:
            c = self.ch.get(u)
            if not c or c.get("missing") or self.dyn_cfg(c["deviceId"]):
                continue
            r = self.guess(c)
            if not r:
                none.append(c["name"]); continue
            g = self.target_group(r[0])
            if self.group_of(u) == g["id"]:
                continue
            self.insert_by_number(u, g["id"])
            moved.append(f"{c['name']} → {g['name']}")
        self.file_lower_copies(uids)
        return moved, none

    # --- saving
    def items_of(self, gids):
        """The collection items for these groups, in order: each channel once (by the string the collection
        already uses for it), sources you excluded left out. Also returns the uids per group (for Preview)."""
        items, used, sections = [], set(), []
        excl = set(self.L.get("excludedSources") or [])
        for gid in gids:
            rows = []
            for uid in self.L["members"].get(gid, []):
                if uid.split("|")[0] in excl:
                    continue
                key = self.key_override.get(uid) or self.key_of(uid)[0]
                if key in used:
                    continue
                used.add(key); items.append(key); rows.append(uid)
            sections.append({"gid": gid, "uids": rows})
        return items, sections

    def plan(self):
        """What a save writes: the main collection, then each group saved separately.
        [{main, gid, slug, name, items, create, adopt, edited}] plus the main collection's sections."""
        L, colls = self.L, self.load_collections()
        main = self.main_collection()
        self.match_collection()
        gids = [g["id"] for g in L["groups"] if (g.get("saveTo") or "main") != "own"]
        if L.get("includeUnsorted") is not False:
            gids.append(UNSORTED)
        items, sections = self.items_of(gids)
        plan = [{"main": True, "gid": None, "slug": (main or {}).get("slug"), "name": coll_name(main) if main else "the main collection", "items": items}]
        for g in L["groups"]:
            if (g.get("saveTo") or "main") == "main" or g.get("collState") == "deleted":
                continue
            coll = next((c for c in colls if c.get("slug") == g.get("collSlug")), None)
            adopt = False
            if not coll:  # first save: reuse an existing collection with the group's name rather than making a second
                same = [c for c in colls if coll_name(c) == (g.get("collName") or g["name"]) and c.get("slug") != (main or {}).get("slug")]
                if len(same) == 1:
                    coll, adopt = same[0], True
            if coll and main and coll.get("slug") == main.get("slug"):
                continue  # same as the main collection: main wins
            plan.append({"main": False, "gid": g["id"], "slug": (coll or {}).get("slug"), "name": coll_name(coll) if coll else (g.get("collName") or g["name"]),
                         "items": self.items_of([g["id"]])[0], "create": not coll, "adopt": adopt})
        last = L.get("lastSaved") or {}
        for p in plan:
            cur = next((c for c in colls if c.get("slug") == p["slug"]), None)
            p["current"] = [_jstr(x) for x in (cur or {}).get("items") or []] if cur else None
            p["edited"] = bool(cur and p["slug"] in last and p["current"] != last[p["slug"]])
        return plan, sections

    def write(self, p):
        """Write one plan entry to the DVR: create or adopt the collection if needed, replace only its items."""
        slug = p["slug"]
        g = next((g for g in self.L["groups"] if g["id"] == p.get("gid")), None)
        if p.get("create"):
            req = urllib.request.Request(self.dvr + "/dvr/collections/channels/new", data=json.dumps({"name": p["name"]}).encode(),
                                         method="POST", headers={"Content-Type": "application/json"})
            with _urlopen(req, 30) as r:
                slug = json.loads(r.read() or b"{}").get("slug")
        if g is not None and (p.get("create") or p.get("adopt")):
            g["collSlug"], g["collName"] = slug, p["name"]
            g.pop("collState", None)
        try:
            fresh = self.get(f"/dvr/collections/channels/{urllib.parse.quote(slug)}") or {}
        except Exception:
            fresh = next((c for c in self.load_collections() if c.get("slug") == slug), {})
        before = [_jstr(x) for x in fresh.get("items") or []]
        if before and before != [_jstr(x) for x in p["items"]]:
            backup_collection(slug, p["name"], before)  # Collections… → Versions can put it back
        self.put(f"/dvr/collections/channels/{urllib.parse.quote(slug)}", dict(fresh, items=p["items"]))
        self.L.setdefault("lastSaved", {})[slug] = [_jstr(x) for x in p["items"]]
        log(f"Saved collection “{p['name']}”: {len(p['items'])} channels{' (created)' if p.get('create') else ''}")
        return slug

    def page_json(self):
        """What the page needs after a layout operation."""
        return {"layout": self.L, "missing": list(self.missing.values()), "keyOverride": self.key_override,
                "guesses": self.guesses_json(), "guessesAsIs": self.guesses_json(as_is=True), "guideTypes": self.guide_json()}

    def commit(self, rev0=None):
        """Write the layout, unless the page or an update changed it since it was read (rev0)."""
        with _layout_lock:
            if rev0 is not None and ((read_layout() or {}).get("rev") or 0) != rev0:
                return False
            write_layout(self.L)
            return True

    # --- DVR I/O
    def get(self, path, timeout=30):
        return json.loads(_http_get(self.dvr + path, timeout) or "null")

    def put(self, path, obj):
        req = urllib.request.Request(self.dvr + path, data=json.dumps(obj).encode(), method="PUT",
                                     headers={"Content-Type": "application/json", "Accept": "application/json"})
        with _urlopen(req, 30) as r:
            return r.read()

    # --- helpers over the layout
    def members(self, gid):
        return self.L["members"].setdefault(gid, [])

    def group_of(self, uid):
        for g, l in self.L["members"].items():
            if uid in l:
                return g
        return UNSORTED

    def dyn_cfg(self, dev):
        return (self.L.get("dynamicSources") or {}).get(dev)

    def src_off(self, c):
        return c["deviceId"] in (self.L.get("excludedSources") or [])

    def number_of(self, uid):
        c = self.ch.get(uid)
        if c:
            return c["number"]
        return (self.L.get("knownInfo") or {}).get(uid, {}).get("number", "")

    def key_of(self, uid):
        c = self.ch.get(uid)
        if c:
            return c["key"], c["altKeys"]
        k = (self.L.get("knownInfo") or {}).get(uid, {}).get("key")
        return _jstr(k if k is not None else uid[uid.index("|") + 1:]), []

    def ensure_group(self, typ):
        L = self.L
        tg = L.setdefault("typeGroups", {})
        g = next((g for g in L["groups"] if tg.get(typ) and g["id"] == tg[typ]), None)
        want = TYPE_DEFAULT_NAMES.get(typ, typ)
        if not g:
            g = next((g for g in L["groups"] if g["name"].lower() in (typ.lower(), want.lower())), None)
        if not g:
            g = {"id": _new_id(), "name": want, "color": PALETTE[len(L["groups"]) % len(PALETTE)]}
            L["groups"].append(g)
            L["members"][g["id"]] = []
        tg[typ] = g["id"]
        return g

    def followers(self, uid):
        return [u for u, c in self.ch.items() if c.get("stackOf") == uid]

    def move(self, uids, to, before=None):
        uids = [u for u in uids if u in self.ch]
        seen, out = set(), []
        for u in uids:
            for x in [u] + self.followers(u):
                if x not in seen:
                    seen.add(x); out.append(x)
        uids = [u for u in out if not ((cfg := self.dyn_cfg(self.ch[u]["deviceId"])) and cfg.get("group") != to and to != EXCLUDED)]
        moving = set(uids)
        if before and before in moving:
            d = self.members(to)
            i = d.index(before) if before in d else -1
            while 0 <= i < len(d) and d[i] in moving:
                i += 1
            before = d[i] if 0 <= i < len(d) else None
        for l in self.L["members"].values():
            for u in uids:
                if u in l:
                    l.remove(u)
        dest = self.members(to)
        at = dest.index(before) if before and before in dest else len(dest)
        dest[at:at] = uids

    def sort_list(self, gid, by):
        l = self.L["members"].get(gid)
        if not l:
            return
        pos = {u: i for i, u in enumerate(l)}
        info = self.L.get("knownInfo") or {}

        def c(u):
            return self.ch.get(u) or {"name": info.get(u, {}).get("name", u), "number": info.get(u, {}).get("number", ""),
                                      "source": info.get(u, {}).get("source", ""), "callsign": "", "favorite": False, "hd": False}
        def ordv(u):  # "My numbers" (layout.ord); unnumbered rows go last, in current order
            m = _NUM_RE.match(_jstr((self.L.get("ord") or {}).get(u)))
            return float(m.group(1)) if m else 1e12 + pos[u]
        keys = {
            "number": lambda u: (num_val(c(u)["number"]), _nat(c(u)["name"]), pos[u]),
            "name": lambda u: (_nat(c(u)["name"]), num_val(c(u)["number"]), pos[u]),
            "source": lambda u: (c(u)["source"].casefold(), num_val(c(u)["number"]), pos[u]),
            "callsign": lambda u: ((c(u)["callsign"] or c(u)["name"]).casefold(), num_val(c(u)["number"]), pos[u]),
            "favorite": lambda u: (0 if c(u)["favorite"] else 1, pos[u]),
            "hd": lambda u: (0 if c(u)["hd"] else 1, pos[u]),
            "mine": lambda u: (ordv(u), pos[u]),
        }
        if by == "reverse":
            l.reverse()
        elif by == "name-desc":
            l.sort(key=lambda u: (num_val(c(u)["number"]), pos[u]))
            l.sort(key=lambda u: _nat(c(u)["name"]), reverse=True)
        elif by in keys:
            l.sort(key=keys[by])

    # --- duplicates and stacks
    def better_key(self, c):
        return better_key(c, self.prio)

    def mark_dups(self):
        r = analyze_dups(self.snap.ch, self.prio, self.L, self.stack_found)
        for c in self.ch.values():
            c["stackOf"] = r["stackOf"].get(c["uid"])
        self.dup_set = {u: [self.ch[x] for x in st["uids"]] for st in r["sets"] for u in st["uids"]}

    def file_lower_copies(self, uids):
        self.mark_dups()
        keep = set(self.L.get("dupKeep") or [])
        moved = self.L.setdefault("dupMoved", {})
        n = 0
        for u in uids:
            lst = self.dup_set.get(u)
            if not lst:
                continue
            k = next((c for c in lst if c["uid"] in keep), lst[0])
            if k["uid"] == u or self.group_of(u) == EXCLUDED:
                continue
            self.move([u], EXCLUDED)
            moved[u] = k["uid"]
            n += 1
            self.log["new"] = [dict(x, group="Excluded", why=f"duplicate of {k['source']}'s copy") if x["uid"] == u else x for x in self.log["new"]]
        return n

    # --- the run
    def save_collections(self):
        """The scheduled update's save: the same plan as Save in the app, written only where that's safe."""
        L = self.L
        if L.get("unsaved"):
            self.log["skipped"].append("you have unsaved changes in the app, so nothing was saved to the DVR (Save there when you're ready)")
            return
        if not self.main_collection():
            self.log["skipped"].append("no collection is chosen in the app yet" if not L.get("collection")
                                       else "the collection you save to isn't on the DVR any more; open the app to pick one")
        plan, _ = self.plan()
        last = L.get("lastSaved") or {}
        for p in plan:
            if p["main"] and not p["slug"]:
                continue
            if p.get("create") or p.get("adopt"):
                self.log["skipped"].append(f"“{p['name']}” has no collection on the DVR yet (Save once in the app)")
                continue
            if p["slug"] not in last:
                self.log["skipped"].append(f"“{p['name']}” hasn't been saved from the app yet")
                continue
            if p["edited"]:
                self.log["skipped"].append(f"“{p['name']}” was changed in Channels since the app last saved it, so it wasn't overwritten")
                continue
            if p["items"] == p["current"]:
                continue
            cur = p["current"] or []
            self.write(p)
            self.log["saved"].append({"name": p["name"], "items": len(p["items"]), "added": len(set(p["items"]) - set(cur)), "removed": len(set(cur) - set(p["items"]))})

    def summary(self):
        lg, parts = self.log, []
        lin = [x for x in lg["new"] if x.get("why") != "event source"]
        ev = [x for x in lg["new"] if x.get("why") == "event source"]
        if lin:
            parts.append(f"{len(lin)} new channel{'s' if len(lin) != 1 else ''}")
        if lg.get("removed"):
            parts.append(f"{len(lg['removed'])} no longer on the DVR (marked missing)")
        if ev or lg["gone"]:
            parts.append(f"events: {len(ev)} added, {len(lg['gone'])} ended")
        if lg["saved"]:
            parts.append("saved " + ", ".join(f"“{s['name']}”" for s in lg["saved"]))
        if lg["skipped"]:
            parts.append(f"{len(lg['skipped'])} not saved")
        return "; ".join(parts) if parts else "No changes"

    def result(self, status, summary):
        return {"status": status, "summary": summary, **self.log}



class Updater:
    """One scheduled (or Update Now) run."""

    def __init__(self, dvr):
        self.dvr = dvr
        self.log = {"new": [], "gone": [], "removed": [], "saved": [], "skipped": [], "notes": []}

    def run(self):
        """The scheduled update: the page's load path (reconcile, filing new channels), then save."""
        L0 = read_layout()
        if not L0 or not L0.get("groups") or not isinstance(L0.get("known"), list):
            return self.result("skipped", "Open the app once first, so it can take a snapshot of your channels.")
        rev0 = L0.get("rev") or 0
        before = json.dumps(L0, sort_keys=True)
        sn = Snapshot(self.dvr)
        sn.load(L0)
        excluded = set(L0.get("excludedSources") or [])
        offline = [n for d, n in sn.offline.items() if d not in excluded]
        if offline:
            return self.result("skipped", f"Couldn't load channels from {', '.join(offline)}; will try again next time.")
        lu = Lineup(sn, L0)
        lu.log = self.log
        lu.open()
        lu.file_new(lu.just_arrived)
        for g in lu.notices.get("deleted") or []:
            self.log["skipped"].append(f"“{g}” was deleted in Channels, so it isn't saved any more (the app flags the group)")
        with _layout_lock:
            if ((read_layout() or {}).get("rev") or 0) != rev0:
                return self.result("skipped", "Your layout changed while updating; will try again next time.")
            lu.save_collections()
            if json.dumps(lu.L, sort_keys=True) != before:
                lu.L["lastAuto"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
                write_layout(lu.L)
        return self.result("ok", self.summary())

    def summary(self):
        return Lineup.summary(self)

    def result(self, status, summary):
        return {"status": status, "summary": summary, **self.log}


def parse_every(v):
    """'off' / '0' → 0; '90' or '90m' → 90; '6h' → 360; '1d' → 1440. Minutes."""
    v = str(v or "").strip().lower()
    if v in ("", "off", "no", "false", "never", "0"):
        return 0
    m = re.match(r"^(\d+(?:\.\d+)?)\s*(m|min|mins|minutes?|h|hr|hrs|hours?|d|days?)?$", v)
    if not m:
        raise ValueError(f"can't read update interval {v!r} (try 30m, 1h, 6h, off)")
    n = float(m.group(1)) * {"h": 60, "d": 1440}.get((m.group(2) or "m")[0], 1)
    return max(5, int(n)) if n else 0


class Scheduler:
    DEFAULT_EVERY = 60

    def __init__(self, dvr):
        self.dvr = dvr
        self.running = None
        self.started = time.time()
        every = env("UPDATE_EVERY")
        try:
            self.env_every = parse_every(every) if every is not None else None
        except ValueError as e:
            print(f"Warning: {e}; using {self.DEFAULT_EVERY} minutes.", file=sys.stderr)
            self.env_every = None

    def every(self):
        st = read_state()
        if st.get("every") is not None:
            return int(st["every"]), "app"
        if self.env_every is not None:
            return self.env_every, "env"
        return self.DEFAULT_EVERY, "default"

    def next_at(self):
        every, _ = self.every()
        if not every:
            return None
        last = (read_state().get("history") or [{}])[0].get("finished")
        base = last if last and last > self.started else self.started - every * 60 + 120  # first check 2 min after start
        return base + every * 60

    def status(self):
        st, (every, src) = read_state(), self.every()
        lay = read_layout() or {}
        return {"every": every, "everyFrom": src, "next": self.next_at() if self.dvr else None, "running": self.running,
                "history": (st.get("history") or [])[:20], "now": time.time(), "rev": lay.get("rev") or 0}

    def run(self, trigger):
        if not self.dvr:
            return {"status": "skipped", "summary": "No Channels DVR set yet.", "trigger": trigger}
        if not _run_lock.acquire(blocking=False):
            return None
        self.running = {"trigger": trigger, "started": time.time()}
        t0 = time.time()
        try:
            try:
                rec = Updater(self.dvr).run()
            except Exception as e:
                rec = {"status": "error", "summary": f"{type(e).__name__}: {e}"[:300]}
            rec.update(trigger=trigger, started=t0, finished=time.time())
            st = read_state()
            st["history"] = ([rec] + (st.get("history") or []))[:50]
            write_state(st)
            print(f"Update ({trigger}): {rec['status']}: {rec['summary']}", flush=True)
            return rec
        finally:
            self.running = None
            _run_lock.release()

    def loop(self):
        while True:
            time.sleep(15)
            n = self.next_at()
            if n and self.dvr and time.time() >= n:  # nothing to do until a DVR is set
                self.run("schedule")

    def start(self):
        threading.Thread(target=self.loop, daemon=True, name="lineup-scheduler").start()


# ---------------------------------------------------------------- Rules
# Where a channel goes is decided by layout["rules"]: one list of rules, each belonging to a group.
# The built-in categories are just the default rules (seeded from the tables above); they are stored and
# edited like any other. See DESIGN.md → Rules.

RULE_KINDS = ("custom", "networks", "names", "playlist", "guide", "language", "categories")
# Playlist group titles that say nothing about content (quality tags, catch-alls): never made into groups
GENERIC_PLAYLIST = re.compile(r"^(undefined|none|other|others|misc|miscellaneous|all|channels?|general|default|uncategori[sz]ed|unknown|live|live tv|tv|fast|free|hd|sd|fhd|uhd|4k|8k|hevc|h\.?26[45]|1080p?|720p?|backup)$", re.I)
_META = re.compile(r"([.^$*+?{}\[\]\\|()])")


def term_frag(t):
    """A term as a regex fragment: /like this/ is a pattern, anything else is literal text."""
    t = str(t)
    if len(t) > 2 and t.startswith("/") and t.endswith("/"):
        return t[1:-1]
    return _META.sub(r"\\\1", t)


def compile_terms(mode, terms):
    body = "|".join(term_frag(t) for t in terms if str(t).strip())
    if not body:
        return None
    pat = {"word": r"\b(%s)(?![a-z])", "prefix": r"\b(%s)", "exact": r"^(%s)$"}.get(mode, "%s") % body
    return re.compile(pat, re.I)


def _split_alts(body):
    out, depth, cls, cur, i = [], 0, False, "", 0
    while i < len(body):
        ch = body[i]
        if ch == "\\" and i + 1 < len(body):
            cur += body[i:i + 2]; i += 2; continue
        if ch == "[":
            cls = True
        elif ch == "]":
            cls = False
        elif not cls and ch == "(":
            depth += 1
        elif not cls and ch == ")":
            depth -= 1
        if ch == "|" and depth == 0 and not cls:
            out.append(cur); cur = ""
        else:
            cur += ch
        i += 1
    out.append(cur)
    return out


def pattern_terms(p):
    """Turn one of the built-in patterns into (mode, terms) that compile back to the same pattern."""
    for mode, rx in (("word", r"\\b\((.*)\)\(\?!\[a-z\]\)"), ("prefix", r"\\b\((.*)\)"), ("exact", r"\^\((.*)\)\$")):
        m = re.fullmatch(rx, p)
        if m:
            body = m.group(1)
            break
    else:
        mode, body = "contains", p
    terms = []
    for a in _split_alts(body):
        plain = re.sub(r"\\(.)", r"\1", a)  # as literal text, if it is literal text
        terms.append(plain if _META.sub(r"\\\1", plain) == a else "/" + a + "/")
    return mode, terms


def _seed_rules():
    """The default rules, in the built-in tables' order. Each: kind, type (which default group), mode, terms, flags."""
    seeds = [{"kind": "networks", "type": "Locals", **dict(zip(("mode", "terms"), pattern_terms(NETWORK_RE.pattern)))}]
    for t, rx in TYPE_RULES:
        seeds.append(dict({"kind": "names", "type": t}, **dict(zip(("mode", "terms"), pattern_terms(rx.pattern))),
                          **({"antenna": False} if t == "Entertainment" else {})))
    for t, rx in GENRE_RULES:
        seeds.append({"kind": "playlist", "type": t, **dict(zip(("mode", "terms"), pattern_terms(rx.pattern)))})
    for t, rx in GUIDE_RULES:
        seeds.append(dict({"kind": "guide", "type": t}, **dict(zip(("mode", "terms"), pattern_terms(rx.pattern))),
                          **({"outright": True} if t in ("Movies", "Sports") else {})))
    seeds.append({"kind": "language", "type": "Spanish", "mode": "exact", "terms": ["es"]})
    for t, words in (("News", ["news"]), ("Sports", ["sport"]), ("Movies", ["movie", "film"]),
                     ("Kids & Family", ["kid", "child", "family", "animation"]), ("Music", ["music"])):
        seeds.append({"kind": "categories", "type": t, "mode": "contains", "terms": words})
    for i, r in enumerate(seeds):
        r["default"] = f"{r['kind']}:{r['type']}"
        r["seed"] = i
    # the seeded rules must file exactly like the tables they came from
    src = dict({f"names:{t}": rx for t, rx in TYPE_RULES}, **{f"playlist:{t}": rx for t, rx in GENRE_RULES},
               **{f"guide:{t}": rx for t, rx in GUIDE_RULES}, **{"networks:Locals": NETWORK_RE})
    for r in seeds:
        if r["default"] in src:
            assert compile_terms(r["mode"], r["terms"]).pattern == src[r["default"]].pattern, r["default"]
    return seeds


SEED_RULES = _seed_rules()
SEED_BY_KEY = {r["default"]: r for r in SEED_RULES}
_seed_hash = lambda r: hashlib.sha1(json.dumps([r["mode"], r["terms"]]).encode()).hexdigest()[:10]

# Custom conditions: field → (label for "why", test)
def _share(c, text):
    g = c.get("guide") or {}
    tot = g.get("total") or 0
    if not tot:
        return 0
    return sum(v for k, v in (g.get("cats") or {}).items() if text.lower() in k.lower()) / tot


COND_FIELDS = {
    "name": ("name contains", lambda c, v, x: v.lower() in f"{c['name']} {c['callsign']}".lower()),
    "source": ("source is", lambda c, v, x: c["deviceId"] == v),
    "playlist": ("playlist group contains", lambda c, v, x: v.lower() in f"{c.get('m3uGroup', '')} {c.get('m3uGenres', '')}".lower()),
    "guide": ("guide airs", lambda c, v, x: _share(c, v) * 100 >= float(x or 50)),
    "station": ("Gracenote ID is", lambda c, v, x: _jstr(c["raw"].get("Station")) in [s.strip() for s in str(v).split(",") if s.strip()]),
    "number": ("channel number between", lambda c, v, x: (num_val(v) if str(v).strip() else -1e18) <= num_val(c["number"]) <= (num_val(x) if str(x or "").strip() else 1e18)),
    "antenna": ("antenna channel", lambda c, v, x: bool(c["hdhr"]) == (str(v).lower() not in ("no", "false", "0"))),
    "affiliate": ("affiliate contains", lambda c, v, x: v.lower() in _jstr(_first(c["raw"].get("Affiliate"), c["raw"].get("affiliate"), c["raw"].get("AffiliateName"), "")).lower()),
    "hd": ("HD", lambda c, v, x: bool(c.get("hd")) == (str(v).lower() not in ("no", "false", "0"))),
    "category": ("DVR category contains", lambda c, v, x: v.lower() in " ".join(_jstr(z) for z in c.get("categories") or []).lower()),
}


def cond_text(cd, names_of_sources=None):
    f, v, x = cd.get("field"), cd.get("value", ""), cd.get("value2", "")
    if f == "guide":
        return f"guide airs {x or 50}%+ “{v}”"
    if f == "number":
        return f"channel number {v or '…'}–{x or '…'}"
    if f in ("antenna", "hd"):
        return ("" if str(v).lower() not in ("no", "false", "0") else "not ") + COND_FIELDS[f][0]
    if f == "source" and names_of_sources:
        v = names_of_sources.get(v, v)
    return f"{COND_FIELDS.get(f, (f,))[0]} “{v}”"


class Rules:
    """layout["rules"] compiled for matching. Evaluation order within each kind: your own rules first (in
    board order of their groups, then list order), then the default rules in their built-in order."""

    def __init__(self, L, devices=()):
        self.L = L
        self.vague = set()  # (deviceId, group title) pairs that cover a whole source: a label, not a category
        self.group_ids = [g["id"] for g in L["groups"]]
        self.src_names = {d["DeviceID"]: d.get("FriendlyName") or d["DeviceID"] for d in devices}
        pos = {g: i for i, g in enumerate(self.group_ids)}
        by_kind = {k: [] for k in RULE_KINDS}
        for i, r in enumerate(L.get("rules") or []):
            if r.get("group") not in pos or r.get("kind") not in by_kind or r.get("off"):
                continue
            order = (1, r.get("seed", 0), 0) if r.get("default") else (0, pos[r["group"]], i)
            item = dict(r, _order=order, _rx=None if r["kind"] == "custom" else compile_terms(r.get("mode", "word"), r.get("terms") or []))
            if r["kind"] == "custom" or item["_rx"]:
                by_kind[r["kind"]].append(item)
        for k in by_kind:
            by_kind[k].sort(key=lambda r: r["_order"])
        self.k = by_kind
        self.antenna_group = L.get("antennaGroup") if L.get("antennaGroup") in pos else None

    def first(self, kind, text, **flt):
        for r in self.k[kind]:
            if any(r.get(f, True) is not v for f, v in flt.items()):
                continue
            m = r["_rx"].search(text)
            if m:
                return r, m
        return None, None

    def custom(self, c):
        for r in self.k["custom"]:
            conds = [cd for cd in r.get("conds") or [] if cd.get("field") in COND_FIELDS]
            if not conds:
                continue
            test = lambda cd: COND_FIELDS[cd["field"]][1](c, str(cd.get("value", "")), cd.get("value2"))
            try:
                ok = any(map(test, conds)) if r.get("when") == "any" else all(map(test, conds))
            except Exception:
                ok = False
            if ok:
                return r, (" or " if r.get("when") == "any" else " and ").join(cond_text(cd, self.src_names) for cd in conds)
        return None, None

    def guide_type(self, c):
        """The group this channel's guide content points to, and its share of the next 24h."""
        g = c.get("guide")
        if not g or not g.get("total"):
            return None
        total = g["total"]
        for r in self.k["language"]:
            for lang in r.get("terms") or []:
                share = (g.get("langs") or {}).get(lang, 0) / total
                if share >= 0.5:
                    return {"gid": r["group"], "share": share}
        rules = self.k["guide"]
        score, order = {}, {}
        for i, r in enumerate(rules):
            order.setdefault(r["group"], i)
        for cat, sec in (g.get("cats") or {}).items():
            if not re.match(r"^sports (non-)?event$", cat, re.I) and GUIDE_SKIP.search(cat):
                continue
            r = next((r for r in rules if r["_rx"].search(cat)), None)
            if r:
                score[r["group"]] = max(score.get(r["group"], 0), 0) + sec
        for r in rules:
            if r.get("outright") and score.get(r["group"], 0) / total >= 0.5:
                return {"gid": r["group"], "share": score[r["group"]] / total}
        if not score:
            return None
        gid, sec = sorted(score.items(), key=lambda kv: (-kv[1], order.get(kv[0], 1e9)))[0]
        share = min(1, sec / total)
        return {"gid": gid, "share": share} if share >= 0.35 else None

    def map_label(self, text):
        if not text:
            return None, None
        for part in [x.strip() for x in re.split(r"[;|,/]", str(text)) if x.strip()]:
            r, m = self.first("playlist", part)
            if r:
                return r, m
        return None, None

    def guess(self, c, as_is=False):
        """Where the rules put this channel: ({"gid": id} or {"name": new group}, why), or None."""
        G = lambda gid, why: ({"gid": gid}, why)
        r, why = self.custom(c)
        if r:
            return G(r["group"], f"your rule for “{self.gname(r['group'])}”: {why}")
        hay = f"{c['name']} {c['callsign']}"
        if c["hdhr"]:
            aff = str(_first(c["raw"].get("Affiliate"), c["raw"].get("affiliate"), c["raw"].get("AffiliateName"), "") or "").strip()
            if aff:
                r, m = self.first("networks", aff)
                if r:
                    return G(r["group"], f"antenna: {aff} affiliate")
                r, m = self.first("names", aff, antenna=True)
                if r:
                    return G(r["group"], f"antenna: {aff} network")
            r, m = self.first("names", hay, antenna=True)
            if r:
                return G(r["group"], f"antenna, name matches “{m.group(0)}”")
            r, m = self.first("networks", hay)
            if r:
                return G(r["group"], f"antenna: {m.group(1).upper()} station")
            gt = self.guide_type(c)
            if gt and gt["share"] >= 0.55:
                return G(gt["gid"], f"antenna, guide data: {round(100 * gt['share'])}% of the next 24h")
            if self.antenna_group:
                return G(self.antenna_group, "antenna channel, no network or content match")
            return None
        grp, gen = c.get("m3uGroup") or "", c.get("m3uGenres") or ""
        if grp or gen:
            if as_is and grp:
                return {"name": first_group(grp)}, f"M3U group “{grp}”"
            r, m = self.map_label(grp)
            if not r:
                r, m = self.map_label(gen)
            if r:
                return G(r["group"], f"M3U group “{grp}”" if grp else f"M3U genres “{gen}”")
            if (grp and self.L.get("playlistGroups") is not False and not GENERIC_PLAYLIST.match(first_group(grp).strip())
                    and (c.get("deviceId"), grp) not in self.vague):
                return {"name": first_group(grp)}, f"M3U group “{grp}”"
        gt = self.guide_type(c)
        if gt:
            return G(gt["gid"], f"guide data: {round(100 * gt['share'])}% of the next 24h")
        cats = " ".join(_jstr(x) for x in c.get("categories") or []).lower()
        if cats:
            r, m = self.first("categories", cats)
            if r:
                return G(r["group"], "channel categories from the DVR")
        r, m = self.first("names", hay)
        if r:
            return G(r["group"], f"name matches “{m.group(0)}”")
        return None

    def gname(self, gid):
        return next((g["name"] for g in self.L["groups"] if g["id"] == gid), "?")


def seed_layout_rules(L):
    """Give a layout the default rules (new layouts, and layouts from before rules existed), and keep unedited
    default rules in step with the current defaults."""
    groups = L["groups"]
    by_id = {g["id"]: g for g in groups}
    if not isinstance(L.get("rules"), list):
        tg = L.get("typeGroups") or {}

        def gid_for(t):
            if tg.get(t) in by_id:
                return tg[t]
            want = TYPE_DEFAULT_NAMES.get(t, t).lower()
            return next((g["id"] for g in groups if g["name"].lower() in (t.lower(), want)), None)
        L["rules"] = []
        for s in SEED_RULES:
            gid = gid_for(s["type"])
            if gid:
                by_id[gid].setdefault("defaultType", s["type"])
                L["rules"].append(dict({k: v for k, v in s.items() if k not in ("type",)}, id=_new_id(), group=gid, hash=_seed_hash(s)))
        if "antennaGroup" not in L:
            L["antennaGroup"] = gid_for("Locals")
    L["rules"] = [r for r in L["rules"] if r.get("group") in by_id]  # a deleted group takes its rules with it
    if L.get("antennaGroup") not in by_id:
        L["antennaGroup"] = None
    for r in L["rules"]:
        s = SEED_BY_KEY.get(r.get("default") or "")
        if not s:
            continue
        r["seed"] = s["seed"]
        if not r.get("edited"):  # unedited: follow the current defaults
            r.update(mode=s["mode"], terms=list(s["terms"]), hash=_seed_hash(s))
            for f in ("antenna", "outright"):
                if f in s:
                    r[f] = s[f]
        r["newerDefault"] = bool(r.get("edited") and r.get("hash") != _seed_hash(s))
    return L


def default_rules_for(gid, L):
    """The default rules a group started with (Rules… → Restore defaults)."""
    g = next((g for g in L["groups"] if g["id"] == gid), None)
    t = (g or {}).get("defaultType")
    return [dict({k: v for k, v in s.items() if k != "type"}, id=_new_id(), group=gid, hash=_seed_hash(s))
            for s in SEED_RULES if t and s["type"] == t]


_img_cache = {}


def build_info():
    """What exactly is running. Docker images carry it from the GitHub build (LINEUP_BUILD_*); a git checkout
    is asked directly; otherwise just APP_VERSION."""
    env = {k: os.environ.get("LINEUP_BUILD_" + k.upper()) for k in ("ref", "commit", "built")}
    if env["commit"]:
        return {"version": APP_VERSION, "ref": env["ref"], "commit": env["commit"], "built": env["built"], "from": "Docker image"}
    if os.path.isdir(os.path.join(HERE, ".git")):
        import subprocess
        def git(*a):
            try:
                return subprocess.run(["git", "-C", HERE, *a], capture_output=True, text=True, timeout=5).stdout.strip() or None
            except Exception:
                return None
        commit = git("rev-parse", "HEAD")
        if commit:
            dirty = bool(git("status", "--porcelain", "--untracked-files=no"))
            return {"version": APP_VERSION, "ref": git("describe", "--tags", "--exact-match") or git("rev-parse", "--abbrev-ref", "HEAD"),
                    "commit": commit, "built": git("log", "-1", "--format=%cI"), "from": "git checkout" + (" (with local changes)" if dirty else "")}
    return {"version": APP_VERSION, "ref": None, "commit": None, "built": None, "from": "file"}


def diagnostics(dvr):
    """A summary for bug reports: versions, source types and counts, layout shape, recent updates, problems.
    Leaves out addresses, source names and channel names, so it's safe to paste publicly."""
    import platform
    b = build_info()
    out = [f"Channels Lineup {APP_VERSION}{' · ' + str(b['ref']) if b['ref'] else ''}{' @ ' + b['commit'][:7] if b['commit'] else ''} ({b['from']}) · Python {platform.python_version()} · {platform.system()} {platform.machine()}"
           f"{' · Docker' if os.path.exists('/.dockerenv') else ''}"]
    try:
        if not dvr:
            raise DvrNotSetUp("no Channels DVR set yet")
        snap = current_snapshot(dvr)
        lay = read_layout() or {}
        lu = Lineup(snap, json.loads(json.dumps(lay)) if lay.get("groups") else None).attach()
        kind = lambda d: "antenna (HDHomeRun)" if is_hdhr(d) else "M3U playlist" if is_m3u(d) else (d.get("DeviceID") or "?").split("-")[0] + " (" + (d.get("Provider") or "other") + ")"
        out.append("Sources (priority order):")
        for i, d in enumerate(snap.devices):
            n = sum(1 for c in snap.ch.values() if c["deviceId"] == d["DeviceID"])
            flags = [f for f, on in (("offline", d["DeviceID"] in snap.offline), ("dynamic", d["DeviceID"] in (lay.get("dynamicSources") or {})),
                                     ("excluded", d["DeviceID"] in (lay.get("excludedSources") or []))) if on]
            out.append(f"  {i + 1}. {kind(d)}: {n} channels{' · ' + ', '.join(flags) if flags else ''}")
        L = lu.L
        rules = L.get("rules") or []
        lu.mark_dups()
        out.append(f"Channels: {len(snap.ch)} visible, {len(snap.hidden_uids)} hidden, {len(lu.missing)} missing · "
                   f"{len({id(v) for v in lu.dup_set.values()})} duplicate sets · "
                   f"{sum(1 for c in snap.ch.values() if c.get('stackOf'))} stacked copies")
        out.append(f"Layout: {len(L['groups'])} groups · rules: {sum(1 for r in rules if r.get('default') and not r.get('edited'))} default, "
                   f"{sum(1 for r in rules if r.get('edited'))} edited defaults, {sum(1 for r in rules if not r.get('default'))} your own · "
                   f"{len(L.get('members', {}).get('__unsorted') or [])} in Unsorted · stack mode {L.get('stackBy') or (snap.stack_found or {}).get('value') or 'number'}"
                   f" · auto-file new {'on' if L.get('autoNew') is not False else 'off'} · unsaved changes {'yes' if L.get('unsaved') else 'no'}")
        out.append(f"Collections managed: {1 if L.get('collection') else 0} main, {sum(1 for g in L['groups'] if (g.get('saveTo') or 'main') != 'main')} separate"
                   f"{' · ' + str(sum(1 for g in L['groups'] if g.get('collState') == 'deleted')) + ' deleted in Channels' if any(g.get('collState') == 'deleted' for g in L['groups']) else ''}")
        g = snap.guide_info or {}
        out.append(f"Guide data: {'loaded, ' + str(g.get('withListings')) + ' channels with listings' if snap.guide_loaded else 'not loaded yet'}"
                   f"{' · notes: ' + '; '.join(map(str, g.get('notes')))[:300] if g.get('notes') else ''}")
        if getattr(snap, "m3u_misses", None):
            out.append(f"Playlists that couldn't be read: {len(snap.m3u_misses)}")
        if Handler.img_error:
            out.append(f"Logo problem: {str(Handler.img_error)[:200]}")
    except Exception as e:
        out.append(f"({e})" if not dvr else f"(couldn't read the DVR: {type(e).__name__}: {e})")
    sch = Handler.scheduler.status() if getattr(Handler, "scheduler", None) else {}
    out.append(f"Automatic updates: {'every %d min' % sch['every'] if sch.get('every') else 'off'} ({sch.get('everyFrom')})")
    for r in (sch.get("history") or [])[:8]:
        out.append(f"  {time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime(r.get('finished') or 0))} {r.get('trigger')}: {r.get('status')}: {r.get('summary')}"
                   + "".join(f"\n      not saved: {x}" for x in r.get("skipped") or []))
    return "\n".join(out) + "\n"


class Handler(BaseHTTPRequestHandler):
    dvr = ""  # empty until an address is set (Settings, CHANNELS_DVR or the command line)
    dvr_default = ""
    dvr_default_from = ""
    img_error = ""
    server_version = "ChannelsLineup/1.0"

    def log_message(self, fmt, *args):
        if env("VERBOSE"):
            super().log_message(fmt, *args)

    # --- helpers ---------------------------------------------------------
    LAYOUT_OPS = ("open", "file-new", "match", "reset", "propose", "apply", "keep", "file-selected", "sort", "plan", "save",
                  "rules", "rules-preview", "rule-defaults")

    def _guesses(self, snap):
        """Where your rules put each channel now (after new playlist or guide data)."""
        lu = Lineup(snap, read_layout())
        return {"guesses": lu.guesses_json(), "guessesAsIs": lu.guesses_json(as_is=True), "guideTypes": lu.guide_json()}

    def _engine(self, op, method):
        """The page's view of the channels (see Snapshot in the update section)."""
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
        if op == "channels" and method == "GET":  # every channel, with playlist categories and the rules' guesses
            return self._send(200, json.dumps(current_snapshot(self.dvr, reload="reload" in q).to_json()))
        snap = current_snapshot(self.dvr)
        if op == "guide" and method == "GET":  # adds guide data (slow the first time: the DVR's XMLTV export)
            info = snap.load_guide(refresh="refresh" in q)
            return self._send(200, json.dumps(dict(self._guesses(snap), guide=info, channels=snap.derived_json())))
        if op == "ref-m3u" and method == "POST":  # category playlist
            url = (json.loads(self._body() or b"{}") or {}).get("url") or ""
            ok = snap.load_ref(url)
            return self._send(200 if ok else 502, json.dumps(dict(self._guesses(snap), summary=snap.ref_summary, error=snap.ref_error, channels=snap.derived_json())))
        if op == "import-m3u" and method == "POST":  # a playlist file picked in the page
            entries = parse_m3u((self._body() or b"").decode("utf-8", "replace"))
            matched, with_group = snap.import_m3u(entries)
            return self._send(200, json.dumps(dict(self._guesses(snap), entries=len(entries), matched=matched, withGroup=with_group, channels=snap.derived_json())))
        if op in self.LAYOUT_OPS and method == "POST":  # layout operations: read the file, change it, write it back
            body = json.loads(self._body() or b"{}") or {}
            with _layout_lock:
                lu, extra, write = Lineup(snap, read_layout()), {}, True
                if op == "reset":  # default groups, everything back in Unsorted; keeps the collection and the snapshot
                    old = lu.L
                    lu = Lineup(snap, dict(new_layout(), **{k: old[k] for k in ("collection", "collectionName", "known", "knownInfo", "rev") if k in old}))
                if op in ("open", "reset"):  # page load: new and missing channels, event sources, the collection's items
                    lu.open()
                    extra = {"arrived": lu.just_arrived, "removed": lu.removed, "removedNames": lu.removed_names,
                             "offlineKept": lu.offline_kept, "deleted": lu.notices.get("deleted") or []}
                else:
                    lu.attach()
                    lu.match_collection()
                if op == "file-new":  # once guide data is in: file the channels that just arrived
                    extra = {"placed": lu.file_new(body.get("uids") or [])}
                elif op == "match":  # the collection to save into changed (or the DVR's list of collections did)
                    extra = {"deleted": lu.reconcile_managed()}
                    lu.match_collection()
                elif op == "propose":  # {uids, asIs} or {dups: true}: suggested moves, nothing changes yet
                    extra, write = {"items": lu.propose_dups() if body.get("dups") else lu.propose(body.get("uids") or [], bool(body.get("asIs")))}, False
                elif op == "apply":  # {ticked: [...], unticked: [...]} from propose
                    extra = {"moved": lu.apply(body.get("ticked") or [], body.get("unticked") or [])}
                elif op == "keep":  # {uid}: keep this copy of a duplicated channel
                    extra = {"moved": lu.keep_copy(body.get("uid"))}
                elif op == "file-selected":  # {uids}
                    moved, none = lu.file_selected(body.get("uids") or [])
                    extra = {"moved": moved, "none": none}
                elif op == "sort":  # {gids, by}
                    for gid in body.get("gids") or []:
                        lu.sort_list(gid, body.get("by") or "number")
                elif op in ("rules", "rules-preview"):  # {gid, rules, settings}: a group's rules from the editor
                    old = lu.rules
                    lu.set_group_rules(body.get("gid"), body.get("rules") or [], body.get("settings"))
                    items = lu.rule_moves(old)
                    matches = lu.rule_matches(body.get("gid"))
                    extra = {"items": items, "matches": len(matches), "sample": matches[:8]}
                    write = op == "rules"
                elif op == "rule-defaults":  # {gid}: the default rules this group started with
                    extra, write = {"rules": default_rules_for(body.get("gid"), lu.L)}, False
                elif op == "plan":  # what Save would write (for the confirmation and Preview)
                    plan, sections = lu.plan()
                    extra, write = {"plan": plan, "sections": sections}, False
                elif op == "save":  # write every collection in the plan
                    plan, _ = lu.plan()
                    done, err = [], None
                    if not plan[0]["slug"]:
                        err = "Pick or create a collection first"
                    else:
                        for p in plan:
                            try:
                                lu.write(p); done.append({"name": p["name"], "items": len(p["items"]), "created": bool(p.get("create"))})
                            except Exception as e:
                                err = f"{p['name']}: {e}"; break
                    if not err:
                        lu.L["unsaved"] = False
                    lu.collections = None
                    extra = {"done": done, "error": err, "collections": lu.load_collections()}
                if write:
                    write_layout(lu.L)
            return self._send(200, json.dumps(dict(lu.page_json(), **extra)))
        if op == "versions" and method == "POST":  # {slug}: earlier versions of a collection the app overwrote
            slug = (json.loads(self._body() or b"{}") or {}).get("slug") or ""
            return self._send(200, json.dumps({"versions": [{"at": v["at"], "items": v["items"]} for v in read_backups(slug)]}))
        if op == "restore" and method == "POST":  # {slug, at}: put an earlier version back (backing up the current one)
            body = json.loads(self._body() or b"{}") or {}
            slug = body.get("slug") or ""
            v = next((v for v in read_backups(slug) if v["at"] == body.get("at")), None)
            if not v:
                return self._send(404, '{"error":"no such version"}')
            lu = Lineup(snap, read_layout())
            fresh = lu.get(f"/dvr/collections/channels/{urllib.parse.quote(slug)}") or {}
            backup_collection(slug, fresh.get("name") or v.get("name") or slug, fresh.get("items") or [])
            lu.put(f"/dvr/collections/channels/{urllib.parse.quote(slug)}", dict(fresh, items=v["items"]))
            # lastSaved is left alone: the app now sees the collection as changed in Channels, so a save asks
            # before overwriting it and scheduled updates leave it as restored
            return self._send(200, json.dumps({"ok": True, "items": len(v["items"])}))
        if op == "analyze" and method == "POST":  # stacks and duplicate sets, for the given settings
            L = json.loads(self._body() or b"{}") or {}
            return self._send(200, json.dumps(analyze_dups(snap.ch, snap.prio, L, (snap.stack_found or {}).get("value"))))
        return self._send(404, '{"error":"unknown engine call"}')

    def _send(self, code, body=b"", ctype="application/json"):
        if isinstance(body, str):
            body = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(n) if n else None

    def _proxy(self, method):
        url = self.dvr + self.path
        data = self._body()
        req = urllib.request.Request(url, data=data, method=method)
        if data is not None:
            req.add_header("Content-Type", "application/json")
        req.add_header("Accept", "application/json")
        try:
            with _urlopen(req, 30) as r:
                self._send(r.status, r.read(), r.headers.get("Content-Type", "application/json"))
        except urllib.error.HTTPError as e:
            self._send(e.code, e.read() or json.dumps({"error": str(e)}))
        except Exception as e:  # DVR unreachable, timeout, etc.
            why = getattr(e, "reason", None) or e
            detail = reach_detail(self.dvr)
            print(f"Couldn't reach the Channels DVR at {bareaddr(self.dvr)} ({method} {self.path.split('?')[0]}): {why}. {detail}", file=sys.stderr, flush=True)
            self._send(502, json.dumps({"error": f"Couldn't reach the Channels DVR at {bareaddr(self.dvr)}. " + (detail or str(why))}))

    def _foreign_origin(self, method):
        """A change requested by some other website's page (a browser on your network can be told to send one):
        browsers say which page a request comes from, so only the app's own page may change things.
        Requests without an Origin (curl, scripts) aren't from a web page and are allowed."""
        if method == "GET":
            return False
        origin = self.headers.get("Origin")
        if not origin:
            return False
        return urllib.parse.urlsplit(origin).netloc.lower() != (self.headers.get("Host") or "").lower()

    def _route(self, method):
        path = self.path.split("?", 1)[0]
        if self._foreign_origin(method):
            return self._send(403, json.dumps({"error": "Changes are only accepted from Channels Lineup's own page."}))
        if method == "GET" and path in ("/", "/index.html"):
            return self._send(200, PAGE, "text/html; charset=utf-8")
        if path == "/local/config" and method == "GET":
            return self._send(200, json.dumps({"dvr": self.dvr, "imgError": Handler.img_error, "version": APP_VERSION, "build": build_info(),
                                            "dvrFrom": "app" if read_state().get("dvr") else Handler.dvr_default_from, "dvrDefault": Handler.dvr_default, "dvrDefaultFrom": Handler.dvr_default_from,
                                            "python": sys.version.split()[0], "hostAlias": "host.containers.internal" if os.path.exists("/run/.containerenv") else "host.docker.internal" if os.path.exists("/.dockerenv") else ""}))
        if path == "/local/dvr" and method in ("POST", "PUT"):  # Settings → Channels DVR: {dvr} (null = back to the default)
            body = json.loads(self._body() or b"{}") or {}
            want = (body.get("dvr") or "").strip() or None
            if not want and not Handler.dvr_default:
                return self._send(400, json.dumps({"error": "Enter your Channels DVR's address, e.g. 192.168.1.50:8089."}))
            try:
                addr = normalise_dvr(want) if want else Handler.dvr_default
                with _urlopen(addr + "/devices", 6) as r:
                    n = len(json.load(r))
            except DvrNotSetUp as e:
                return self._send(502, json.dumps({"error": str(e)[0].upper() + str(e)[1:]}))
            except Exception as e:
                why = getattr(e, "reason", None) or e
                detail = reach_detail(addr) if isinstance(e, (urllib.error.URLError, OSError)) and not isinstance(e, urllib.error.HTTPError) else ""
                msg = f"No Channels DVR answered at {bareaddr(addr)}. " + (detail or str(why))
                print(f"{msg} ({type(e).__name__}: {why})", file=sys.stderr, flush=True)
                return self._send(502, json.dumps({"error": msg}))
            if method == "PUT":  # connect: remember it and switch everything over
                st = read_state()
                if want:
                    st["dvr"] = want
                else:
                    st.pop("dvr", None)
                write_state(st)
                Handler.dvr = Handler.scheduler.dvr = addr
                _snapshot["snap"] = None
                _guide_cache["at"] = 0
            if method == "PUT":
                print(f"Connected to Channels DVR at {addr} ({n} source{'s' if n != 1 else ''}), set in the app.", flush=True)
            return self._send(200, json.dumps({"ok": True, "dvr": addr, "sources": n}))
        if not Handler.dvr and (path.startswith(("/local/engine/",) + PROXY_PREFIXES) or path == "/settings"
                                or (path == "/local/update" and method == "POST")):
            return self._send(409, json.dumps({"error": "No Channels DVR set yet. Enter its address to get started.", "needsDvr": True}))
        if path == "/local/diagnostics" and method == "GET":
            return self._send(200, diagnostics(self.dvr), "text/plain; charset=utf-8")
        if path == "/local/layout":
            with _layout_lock:
                if method == "GET":
                    if os.path.exists(LAYOUT_FILE):
                        with open(LAYOUT_FILE, "rb") as f:
                            return self._send(200, f.read())
                    return self._send(200, "null")
                if method == "PUT":
                    lay = json.loads(self._body() or b"null")
                    if not isinstance(lay, dict):
                        return self._send(400, '{"error":"layout must be an object"}')
                    cur = (read_layout() or {}).get("rev") or 0
                    if "rev" in lay and (lay.get("rev") or 0) != cur:  # changed by the scheduled update since the page loaded it
                        return self._send(409, json.dumps({"error": "layout changed by the scheduled update", "rev": cur}))
                    return self._send(200, json.dumps({"ok": True, "rev": write_layout(lay)}))
        if path == "/local/help" and method == "GET":
            return self._send(200, GUIDE, "text/markdown; charset=utf-8")
        if path.startswith("/local/engine/"):
            op, t0 = path[len("/local/engine/"):], time.time()
            try:
                return self._engine(op, method)
            finally:
                log(f"{op}: {(time.time() - t0) * 1000:.0f} ms")
        if path.startswith("/local/m3u/") and method == "GET":
            dev = urllib.parse.unquote(path[len("/local/m3u/"):])
            entries, origin, notes = m3u_for_device(self.dvr, dev)
            return self._send(200, json.dumps({"entries": entries, "origin": origin, "notes": notes}))
        if path == "/local/guide-profile" and method == "GET":
            if "refresh" in self.path:
                _guide_cache["at"] = 0
            return self._send(200, json.dumps(guide_profiles(self.dvr)))
        if path == "/local/img" and method == "GET":  # same-origin copy of a channel logo, so the page can tell dark logos from light ones
            url = (urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("u") or [""])[0]
            if not re.match(r"https?://", url):
                return self._send(400, "{}")
            hit = _img_cache.get(url)
            if hit is None:
                hit = (b"", "")
                # In a container, a logo served from this same machine by its LAN name may not be reachable
                # (Podman maps that address to the container itself): then try the host alias.
                import errno
                tries = [url, url]
                while tries:
                    u = tries.pop(0)
                    try:
                        req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0 (ChannelsLineup)"})
                        with _urlopen(req, 8) as r:
                            hit = (r.read(2_000_000), r.headers.get("Content-Type", "image/png"))
                        break
                    except Exception as e:
                        if u != url:
                            break
                        if Handler.img_error != f"{type(e).__name__}: {e}"[:300]:
                            log(f"Logo couldn't be fetched ({urllib.parse.urlsplit(url).netloc}): {type(e).__name__}: {e}")
                        Handler.img_error = f"{type(e).__name__}: {e}"[:300]
                        code = getattr(getattr(e, "reason", None), "errno", None)
                        if code in (errno.ENETUNREACH, errno.EHOSTUNREACH, errno.ECONNREFUSED) and host_alias_url(url):
                            tries = [host_alias_url(url)]  # unreachable by name: try the host alias instead
                        else:
                            time.sleep(0.2)
                if hit[0]:
                    if len(_img_cache) > 3000:
                        _img_cache.clear()
                    _img_cache[url] = hit
            if not hit[0]:
                return self._send(404, "{}")
            self.send_response(200); self.send_header("Content-Type", hit[1]); self.send_header("Content-Length", str(len(hit[0])))
            self.send_header("Cache-Control", "max-age=86400"); self.end_headers(); self.wfile.write(hit[0]); return
        if path == "/local/fetch-m3u" and method == "GET":
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            url = (q.get("url") or [""])[0]
            if not re.match(r"https?://", url):
                return self._send(400, '{"error":"url must start with http:// or https://"}')
            try:
                return self._send(200, json.dumps({"entries": parse_m3u(_http_get(url, 60)), "origin": url}))
            except Exception as e:
                return self._send(502, json.dumps({"error": f"Couldn't fetch {url}: {e}"}))
        if path == "/local/parse-m3u" and method == "POST":
            text = (self._body() or b"").decode("utf-8", "replace")
            return self._send(200, json.dumps({"entries": parse_m3u(text), "origin": "uploaded file"}))
        if path == "/local/update":
            sch = Handler.scheduler
            if method == "GET":
                return self._send(200, json.dumps(sch.status()))
            if method == "POST":  # Update now
                rec = sch.run("manual")
                if rec is None:
                    return self._send(409, json.dumps({"error": "an update is already running"}))
                return self._send(200, json.dumps(rec))
            if method == "PUT":  # {"every": minutes, 0 = off, null = back to the default}
                body = json.loads(self._body() or b"{}")
                st = read_state()
                if body.get("every") is None:
                    st.pop("every", None)
                else:
                    st["every"] = max(0, int(body["every"]))
                write_state(st)
                return self._send(200, json.dumps(sch.status()))
        if path == "/settings":  # read-only: used for the DVR's source priority
            return self._proxy("GET") if method == "GET" else self._send(405, '{"error":"read only"}')
        if path.startswith(PROXY_PREFIXES):
            return self._proxy(method)
        self._send(404, '{"error":"not found"}')

    def _safe_route(self, method):
        """Any failure becomes a readable error for the page instead of a dropped connection."""
        try:
            self._route(method)
        except (BrokenPipeError, ConnectionResetError):
            pass  # the browser went away
        except DvrNotSetUp as e:
            self._send(502, json.dumps({"error": str(e)[0].upper() + str(e)[1:]}))
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            why = getattr(e, "reason", None) or e
            detail = reach_detail(self.dvr) if Handler.dvr else ""
            print(f"Couldn't reach the Channels DVR at {bareaddr(self.dvr)} ({self.command} {self.path.split('?')[0]}): {why}. {detail}", file=sys.stderr, flush=True)
            self._send(502, json.dumps({"error": f"Couldn't reach the Channels DVR at {bareaddr(self.dvr)}. " + (detail or str(why))}))
        except Exception as e:
            import traceback
            traceback.print_exc()
            self._send(500, json.dumps({"error": f"Something went wrong: {type(e).__name__}: {e}"}))

    def do_GET(self):
        self._safe_route("GET")

    def do_PUT(self):
        self._safe_route("PUT")

    def do_POST(self):
        self._safe_route("POST")

    def do_DELETE(self):
        self._safe_route("DELETE")


def main():
    ap = argparse.ArgumentParser(description="Channels Lineup: group and order Channels DVR channels into channel collections.")
    ap.add_argument("dvr", nargs="?", default=None,
                    help="Channels DVR address, e.g. 192.168.1.50 or 192.168.1.50:8089 (default: $CHANNELS_DVR; if neither is "
                         "given, the page asks for it. An address chosen in the app's Settings wins)")
    ap.add_argument("--port", type=int, default=int(env("PORT") or "8189"), help="Port for this page (default 8189)")
    ap.add_argument("--host", default=env("HOST") or "127.0.0.1",
                    help="Interface to listen on (default 127.0.0.1; use 0.0.0.0 to open from other devices, e.g. in Docker)")
    ap.add_argument("--no-browser", action="store_true", default=bool(env("NO_BROWSER")),
                    help="Don't open a browser automatically")
    a = ap.parse_args()
    given = (a.dvr or "").strip()
    from_env = (os.environ.get("CHANNELS_DVR") or "").strip()
    Handler.dvr_default = normalise_dvr(given or from_env) if (given or from_env) else ""
    Handler.dvr_default_from = "command line" if given else "CHANNELS_DVR" if from_env else ""
    saved = read_state().get("dvr")  # chosen in the app (Settings → Channels DVR): wins over the above
    Handler.dvr = normalise_dvr(saved) if saved else Handler.dvr_default
    Handler.scheduler = Scheduler(Handler.dvr)
    if not Handler.dvr:
        print("No Channels DVR set yet: open the page and enter its address.", flush=True)
    else:
        try:
            with _urlopen(Handler.dvr + "/devices", 5) as r:
                n = len(json.load(r))
            print(f"Connected to Channels DVR at {Handler.dvr} ({n} source{'s' if n != 1 else ''})"
                  f"{' (address set in the app)' if saved else ''}.", flush=True)
        except Exception as e:
            print(f"Warning: couldn't reach Channels DVR at {Handler.dvr} ({e}).", file=sys.stderr)
            print("The page will still start; check the address in the app's Settings if channels don't load.", file=sys.stderr)

    srv = ThreadingHTTPServer((a.host, a.port), Handler)
    Handler.scheduler.start()
    every, src = Handler.scheduler.every()
    print(f"Scheduled update: {'every %d min' % every if every else 'off'} ({ {'app': 'set in the app', 'env': 'UPDATE_EVERY', 'default': 'default'}[src] })", flush=True)
    url = f"http://localhost:{a.port}/"
    print(f"Channels Lineup running at {url}  (listening on {a.host}; layout in {LAYOUT_FILE})  (Ctrl+C to stop)", flush=True)
    if not a.no_browser:
        try:
            webbrowser.open(url)
        except Exception:
            pass
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
