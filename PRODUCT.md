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
- Documents are read in the app and saved as a single HTML file.
- Downloads are for personal study; lecture videos and documents are not to be shared.

## Brand Commitments

The user asked for the GUI to follow Tiimo's design approach. Tiimo's name, logo and mascot are not used.

## Evidence on Hand

Real downloaded lectures under `eclass_downloads/` and the list in `videos.json`.

## Product Principles

- One clear next step per lecture.
- Long work shows where it is and can be stopped.
- Transcripts are machine output and are presented as such.
- Nothing leaves the machine except requests to e-class and its video server.
