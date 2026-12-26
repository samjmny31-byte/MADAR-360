---
name: madar-layout
description: Verify MADAR RTL pages, navigation, form alignment and responsive cards after layout changes.
---
Read DESIGN.md. From the repository root run python qatools/test_ui.py index.html --static-only. Run python qatools/test_ui.py index.html with an available Playwright Chromium. Open qatools/layout.html served beside the public preview. Require nine rows and three sizes. Record actual failures, distinguish missing binaries, and check the longest Arabic labels and the English fields. Never send real data.
