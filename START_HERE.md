# 開始方式

1. 在 GitHub 建立 pinconflict，建議初始化 README 或直接建立 AGENTS.md。
2. 手機只需上傳 AGENTS.md 到根目錄並 Commit；它已包含完整規格、三個範例與 34 項驗收。若使用 ZIP，請解壓後上傳全部檔案，不要把 ZIP 附加到 Copilot 對話。
3. 進入 GitHub Copilot，選擇 pinconflict / main 與 GitHub-hosted 雲端環境；不需 Issue，不需 VS Code。
4. 貼上下列 Prompt。

Read AGENTS.md in full and implement the complete PinConflict v0.1.0 project, including all tests, CI, documentation and final closeout. If only AGENTS.md exists, create its specified fixtures exactly. Use one branch and one PR for the entire project. Work only in the selected GitHub-hosted cloud repository. Do not access local files, other repositories or credentials. Run all checks and fix failures. Do not weaken acceptance criteria, fabricate results, merge, tag or publish releases. Report any actual blocker.

5. CI 全部成功後，審查並合併唯一 PR。MIT 授權由你審核確認，不發 Release。
