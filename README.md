# Market Radio

毎朝10分、前日の市況をやさしい英語と日本語で交互に読み上げるポッドキャスト。

- 登録先（iPhoneのポッドキャストアプリ →「ライブラリ」→ 右上「…」→「URLで番組をフォロー」）：
  `https://gould1006.github.io/market-radio/feed.xml`
- 台本は `episodes/YYYY-MM-DD.json`（Claudeが毎朝作成）。push されると GitHub Actions が音声とフィードを作って公開する
- 置くのは一般的な市況の解説だけ。個人の保有・売買の判断は入れない

## 台本の形式

```json
{
  "date": "2026-12-02", "date_en": "December 2nd", "date_ja": "12月2日",
  "title_ja": "短いタイトル", "summary_ja": "2〜3文の要約",
  "segments": [{"en": "English sentence.", "ja": "日本語訳。"}],
  "vocab": [{"en": "word", "ja": "意味", "example_en": "Example.", "example_ja": "例文訳。"}],
  "practice": [{"q_en": "Question?", "hint_ja": "ヒント", "answer_en": "Model answer.", "answer_ja": "訳。"}],
  "sources": ["https://..."]
}
```
