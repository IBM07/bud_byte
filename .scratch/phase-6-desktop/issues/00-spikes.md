Status: claimed
Type: research
Acceptance: each question below has a measured answer in this file; the owner has seen the result for browser jobs

# T0 Prove the risky parts (throwaway code in the scratchpad, nothing kept)

Needs the owner's OK before running: it uses their Chrome and their Claude plan.

- [ ] `claude -p --chrome` with the prompt on standard input finishes a small check on https://budbyte.vercel.app with nobody at the keyboard. The docs don't say print mode works with `--chrome`.
- [ ] The same with the Windows screen locked.
- [ ] Only the browser tools are available, and an unlisted site (example.com) is **refused by a rule**, not by the prompt: open it directly, by a link, and by a redirect. If no rule can do this, browser jobs stop and go back to the owner.
- [ ] Stopping the process tree ends the job, and no tab keeps working.
- [ ] A screenshot from the job can be saved to a file we can send.
- [ ] A job that creates a Meet returns its link. Note whether screen sharing can be started (not promised).
- [ ] A PyInstaller tray program starts, holds a WebSocket and isn't blocked by Windows. Note size and memory.
- [ ] Recording 60 s at 10 fps without sound: file size, CPU and package size for the recording library.

## Comments
- 2026-12-31, first run (Claude Code 2.1.224, model `sonnet`, Brave). Chrome isn't running on this PC; the Claude extension is in Brave and Edge.
  - **Works:** `claude -p --chrome` with the prompt on standard input, nobody at the keyboard. About 35 s and $0.21 (its own estimate) for 9 to 10 steps.
  - **Must be shut out:** without `--strict-mcp-config` and `ENABLE_CLAUDEAI_MCP_SERVERS=false`, the job also loads the user's claude.ai connectors (mail, hosting and more, 225 tools). That one run used 585k tokens, estimated at $3.64. With both set, only browser tools are there.
  - **The listed-sites limit fails in the user's own browser.** No built-in site rule: example.com opened freely. A hook that checks `navigate` blocked it when typed, but a click on a link went to github.com. Redirects have the same gap.
  - **Alternative that held:** a separate browser profile behind a small local filter (`--proxy-server`, HTTPS to listed hosts only). It let budbyte.vercel.app through and blocked example.com and a bare IP address (1.1.1.1). Not tested yet: a signed-in profile with the extension, which also needs Claude's own addresses and each site's helper addresses on the list.
  - **Tray program:** PyInstaller folder build is 35 MB, uses about 40 MB of memory, held its WebSocket and wasn't blocked when run on the PC that built it. A downloaded copy may still be.
  - **Recording:** `mss` + `av`, 1920x1080, 10 fps: 0.21 MB for 20 s of a mostly still screen, 1.4% CPU, 222 MB memory. `av` adds about 80 MB to the install.
  - **Not tested:** locked screen, Stop, saving a screenshot, Meet. They wait for the owner's choice about the separate profile.
  - **Filter checked again with Playwright (its own Chromium, blank profile):** budbyte.vercel.app/status loaded with its title, a link click to github.com failed with `ERR_TUNNEL_CONNECTION_FAILED`, and http://example.com got the filter's 403. (The Brave run above only proves connections: its page dumps were empty.)
