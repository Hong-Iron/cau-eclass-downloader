# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Stack

An independent app window (pywebview) over a local-only Python server, with plain HTML/CSS/JS. The existing tkinter downloader stays as it is.

## Users

A Chung-Ang University student who takes or took courses on e-class and studies from their own recorded lectures on an Apple Silicon Mac.

## Product Purpose

Log in to e-class, download lecture videos, turn the speech into text, pull one 1280×720 keyframe per slide, and read them matched as a document.

## Positioning

Each slide of a lecture sits next to exactly what was said while it was on screen, made entirely on the student's own machine.

## Operating Context

Lectures are 45–80 minute screen recordings of white slides with cumulative red handwriting, spoken in Korean with English technical terms. Login happens by hand in a separate Chrome window.

## Capabilities and Constraints

- Login, list refresh and download reuse the existing eclass modules; no password is ever read or stored.
- Transcription runs locally with TeamUNIVA/qwen3_asr_1.7b_ko through mlx-audio; a one-hour lecture takes on the order of ten minutes.
- Documents are read, searched (speech and machine-read slide text) and corrected in the app, and saved as a print-ready PDF.
- Claude access is read-only lecture tools, either through the user's own Claude Code run headless from the app or a local MCP server for the Claude desktop app; the app holds no API key or Claude login.
- Downloads are for personal study; lecture videos and documents are not to be shared.

## Brand Commitments

The visual world started from Tiimo's approach (kept as the "라일락" theme). The default is now a study-desk world: ivory paper, blue-black ink, a highlighter yellow and the professor's red pen. Tiimo's name, logo and mascot are not used.

## Evidence on Hand

Real downloaded lectures under `eclass_downloads/` and the list in `videos.json`.

## Product Principles

- One clear next step per lecture.
- Long work shows where it is and can be stopped.
- Transcripts are machine output and are presented as such.
- Nothing leaves the machine except requests to e-class, its video server, and a version-number check against GitHub releases at each start. The one opt-in exception: when the user asks Claude (in the app through their Claude Code, or in the connected Claude desktop app), what Claude reads to answer them (transcript text, slide images) goes to Anthropic.
