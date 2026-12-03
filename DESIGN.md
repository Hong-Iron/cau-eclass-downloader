---
name: 강의 노트
description: Lectures laid out like a day plan, one time block per slide
colors:
  paper: "#f7f5f0"
  surface: "#ffffff"
  ink: "#161613"
  ink-soft: "#55534e"
  lilac: "#ebe6ff"
  lilac-mid: "#d5ccfb"
  violet: "#7b62e0"
  violet-deep: "#46388a"
  line: "#e4e0d8"
  block-lilac: "#e9e3ff"
  block-peach: "#ffe5d4"
  block-mint: "#d9f0e4"
  block-sky: "#dbeafb"
  block-butter: "#fbefc4"
  danger: "#8f2f23"
  danger-bg: "#fde3dc"
typography:
  headline:
    fontFamily: "-apple-system, BlinkMacSystemFont, Apple SD Gothic Neo, Pretendard, sans-serif"
    fontSize: "28px"
    fontWeight: 750
    lineHeight: 1.25
    letterSpacing: "-0.02em"
  body:
    fontFamily: "-apple-system, BlinkMacSystemFont, Apple SD Gothic Neo, Pretendard, sans-serif"
    fontSize: "15px"
    lineHeight: 1.6
rounded:
  field: "12px"
  card: "18px"
  block: "24px"
  pill: "999px"
components:
  button-primary:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.surface}"
    rounded: "{rounded.pill}"
    padding: "10px 18px"
  button-soft:
    backgroundColor: "{colors.lilac}"
    textColor: "{colors.violet-deep}"
    rounded: "{rounded.pill}"
    padding: "10px 18px"
---

# Design System: 강의 노트

## Overview

**Creative North Star: "A lecture is a day plan"**

Follows Tiimo's design approach without its name, logo or mascot: calm lavender and warm off-white, near-black pill actions, soft rounded blocks, and a vertical time rail. Light theme only.

## Colors

- Lilac fills the sidebar and the current step; violet marks progress, time labels and focus.
- Ink is reserved for the single primary action and the time pills.
- Five pastel block colours cycle through slides. They separate neighbours and carry no meaning.
- Mint means done, peach means the video is downloaded, red-tinted means something failed.

## Typography

System Korean sans throughout. Headings are heavy and tight; transcript text runs at line height 1.75 with a 70ch limit. Times use tabular figures.

## Layout

308px sidebar (260px under 1000px) and one scrolling work area. Document: 68px time rail plus a slide block. From 1180px the slide sits beside its transcript; below that it sits above. In both, the slide stays pinned while its transcript scrolls.

## Elevation & Depth

Flat, separated by colour. Shadows mark only the selected lecture and the floating player.

## Components

- One solid ink button per view; other actions are outlined or lilac.
- Four-step track: round markers, a ring for the running step, a check when done.
- Icons are inline SVG with a 1.9 stroke.
- Every time label is a button that plays the video from that moment; the player docks bottom right and the paragraph being heard is tinted.

## Do's and Don'ts

- Do keep a slide and its words visible together.
- Do say that transcripts are machine output.
- Don't add a second solid button to a view.
- Don't use Tiimo's logo, mascot or fonts.
