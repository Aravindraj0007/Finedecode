# Team Glitch

**Tech for Good 2026** · GDG Coimbatore · Build weekend Aug 8–9, GRD College

**Track:** AI for Strong Institutions
**Team code:** TEAM-071

## Problem

Bank customers opening a new account or credit card — like Priya, opening her first savings account on her phone between classes — are handed a legal document they are expected to read, understand, and agree to within minutes, often for the first time. Buried in that document are the clauses that matter most: maintenance fees, overdraft charges, early closure penalties, and rate triggers. Because the language is inaccessible and the moment is rushed, most people accept these terms without understanding them, and only discover the cost when a fee hits their account weeks later. Our solution intervenes at that exact moment — before the signature — by surfacing the handful of clauses most likely to cost the user money, rewritten in plain English.

## Who it helps

Priya is 20, opening her first savings account online during a break between classes. She's handed a terms and conditions document she's never had to read before, on a phone screen, with no one beside her to explain it — and a few minutes before she's expected to accept it. She has no idea whether a maintenance fee kicks in if her balance drops too low, or what happens if she closes the account early.

Priya represents our primary user: first-time account holders — people opening their first checking account or credit card, with no prior experience reading financial legal documents and no professional guidance available in the moment of signing. This is the narrowest, highest-friction version of the problem: a single document, a clear financial cost, and a decision made in minutes.

The same core mechanism extends to related groups facing the same moment: non-native speakers navigating an added language barrier, small business owners without an on-retainer lawyer, and elderly or long-time customers exposed to auto-renewing terms and rate changes. We're building for someone like Priya first because solving her narrower case proves the mechanism before we broaden it

## Solution

FinDecode scans a financial document at the moment a user is about to sign it and surfaces the clauses most likely to cost them money — rewritten in plain English, each linked back to the exact source sentence so the user can verify it themselves.

Scope: upload a bank account or credit card terms document, get back three clauses — a fee, a penalty/trigger, and a rate/renewal risk — each with a one-line explanation and a click-through to the source. Standalone web page, no login, no stored documents, no bank integration required.

Core AI capability: simplification grounded in the source text — turning one real clause into an accurate plain-English sentence the user can verify. That's what we build and test for real. Clause detection is a single well-crafted prompt (the document fits entirely in context), not a separate detection model — a fair simplification for 24 hours, since nothing about what the AI reads or outputs is faked, only how it locates versus explains.

Every result is labeled: "the clauses we found, not a complete review." We never imply a clause we didn't flag doesn't exist.

Multilingual output, more document types, full risk scoring, and Q&A chat are next steps once this loop is proven.

Smallest distribution step: a no-install shareable link, handed directly to a few first-time account holders in our own network to test on their actual bank documents before signing. If it helps, next step is a QR code through a campus orientation or financial-aid office — reaching people right before they sign, with no bank partnership required.

## Architecture

User
  │
  ▼
Web App (single page)
  │
  ▼
Frontend (React + Tailwind)
  │
  ▼
Backend API (FastAPI)
  │
  ▼
PDF Text Extraction (pdfplumber / PyMuPDF)
  │
  ▼
Single LLM Prompt (full document as context)
  │
  ├──► Locate 3 clauses: fee, penalty/trigger, rate/renewal
  ├──► Rewrite each in plain English
  └──► Return exact source sentence for each
  │
  ▼
Results View
(3 clause cards + highlighted source text + "not a complete review" label)

## Tech stack

React.js, Tailwind CSS, FastAPI, PyMuPDF / pdfplumber (PDF text extraction), Anthropic SDK or OpenAI SDK (single extraction-and-simplification call).

## Getting started

1. Accept your collaborator invite (check your email / GitHub notifications).
2. Clone this repo and start building.
3. Commit early and often — this repo is what you present on the day.

---

_Created automatically when your proposal was validated._