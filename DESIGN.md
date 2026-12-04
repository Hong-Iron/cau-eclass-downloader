---
name: 강의 노트
description: Lectures laid out like a study desk, one block per slide on a time rail
colors:
  paper: "#f6f3ec"
  surface: "#fffdf8"
  side: "#ebe6da"
  ink: "#1b1d24"
  ink-soft: "#52545d"
  accent: "#2f4fb5"
  accent-deep: "#1f3a8a"
  accent-soft: "#e2e7f7"
  accent-mid: "#c3cef0"
  highlighter: "#ffe27a"
  red-pen: "#e5484d"
  line: "#e3ded3"
  block-blue: "#e2e8f6"
  block-sand: "#f5e5d4"
  block-sage: "#dbeadd"
  block-rose: "#f2dfe2"
  block-butter: "#f4ebc6"
  danger: "#962a1f"
  danger-bg: "#fbe0da"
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
    backgroundColor: "{colors.accent-deep}"
    textColor: "{colors.surface}"
    rounded: "{rounded.pill}"
    padding: "10px 18px"
  button-soft:
    backgroundColor: "{colors.accent-soft}"
    textColor: "{colors.accent-deep}"
    rounded: "{rounded.pill}"
    padding: "10px 18px"
---

# Design System: 강의 노트

## Overview

**Creative North Star: "A study desk"**

Ivory paper, blue-black ink, a yellow highlighter on the paragraph being heard and on search matches, and the professor's red pen in the logo. Soft rounded blocks on a vertical time rail stay from the first (Tiimo-inspired) version, which lives on as the 라일락 theme. The logo is a note page set down askew on an ink-blue tile: a slide with a red underline above three lines of transcript, one highlighted.

## Colors

- Four themes share one set of CSS variables: 종이 (default), 라일락, 숲, and 밤 (dark, for late study). Every colour in the app comes from those variables.
- The accent marks progress, time labels, focus and the current step; the solid accent button is the one primary action per view.
- Five pale block tones cycle through slides. They separate neighbours and carry no meaning.
- Highlighter yellow means "here": the paragraph playing, a search match.
- Green means done, orange means the video is downloaded, red-tinted means something failed.

## Typography

System Korean sans throughout. Headings are heavy and tight; transcript text runs at line height 1.75 with a 70ch limit. Times use tabular figures.

## Layout

Sidebar (308px default) and one scrolling work area, with an optional Claude panel docked right (it floats over the page below 1100px). Document: 68px time rail plus a slide block. By default the slide sits above its transcript and stays pinned while the transcript scrolls. Settings (a page of its own, not a popover) holds the theme and the layout choices: side by side, fit to window, slides only, text only; list left, right or hidden; video floating, docked right or on top. Every boundary can be dragged: sidebar, docked video, Claude panel, and the slide/text split in side-by-side mode; the floating video moves by its grip or bar and resizes from its top-left corner. Sizes and position persist.

## Elevation & Depth

Flat, separated by colour. Shadows mark only the selected lecture and floating surfaces (player, update notice).

## Components

- One solid accent button per view; other actions are outlined or soft accent.
- Four-step track: round markers, a ring for the running step, a check when done.
- Icons are inline SVG with a 1.9 stroke.
- Every time label is a button that plays the video from that moment, including times in Claude's answers; the player docks bottom right and the paragraph being heard is highlighted.
- Paragraphs show a quiet 고치기 control on hover; corrected ones carry a small green 고침 tag that keeps the first wording in its tooltip.
- The PDF is a print surface of its own: A4, one slide per page, times in a left column, ink on white.

## Do's and Don'ts

- Do keep a slide and its words visible together.
- Do say that transcripts are machine output.
- Don't add a second solid button to a view.
- Don't use Tiimo's logo, mascot or fonts.
- Don't hard-code a colour outside the theme variables.
