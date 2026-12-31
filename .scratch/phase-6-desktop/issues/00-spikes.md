Status: open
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
