# Data Export Guide

Instructions for exporting chat histories from Claude, OpenAI/ChatGPT, and Google Gemini.

## Claude

### Step-by-step

1. **Log in** to [Claude.ai](https://claude.ai)
2. Click your **profile** (bottom left) → **Settings**
3. Scroll to **Data & Privacy**
4. Click **Download** → **Download all conversations**
5. Claude generates a ZIP with all your conversations in JSON format

### File Structure

```
conversations_export/
└── conversations.json    # Array of conversation objects
```

### Expected Fields

Each conversation object contains:
```json
{
  "id": "abc123...",
  "name": "Conversation title",
  "created_at": "2024-01-15T10:30:00Z",
  "chat_messages": [
    {
      "role": "user",
      "text": "Your message..."
    },
    {
      "role": "assistant",
      "text": "Claude's response..."
    }
  ]
}
```

### Where to Place

Extract `conversations.json` and place in:
```
data/conversations.json
```

---

## OpenAI / ChatGPT

### Step-by-step

1. **Log in** to [ChatGPT](https://chatgpt.com)
2. Click your **profile** (bottom left) → **Settings**
3. Scroll to **Data & Privacy** → **Export your data**
4. Click **Request export**
5. OpenAI emails you a download link (usually within 30 min–24 hours)
6. Download the ZIP file

### File Structure

```
conversations/
├── conversations-000.json
├── conversations-001.json
├── ...
├── conversations-005.json
└── shared_conversations.json    # (optional, metadata-only)
```

### Expected Fields

Each conversation file is a JSON object with a tree structure:

```json
{
  "title": "Conversation title",
  "create_time": 1705315800,
  "update_time": 1705320000,
  "mapping": {
    "node-id-123": {
      "id": "node-id-123",
      "parent": "node-id-122",
      "children": ["node-id-124"],
      "message": {
        "id": "msg-123",
        "author": {
          "role": "user"  // or "assistant"
        },
        "content": {
          "content_type": "text",
          "parts": ["Your message text..."]
        },
        "create_time": 1705315800
      }
    }
    // ... more nodes
  },
  "current_node": "node-id-final"  // Entry point — walk from here to root
}
```

### How to Parse

The pipeline walks the tree from `current_node` backward via parent pointers to reconstruct the conversation:
1. Start at `current_node`
2. Follow `parent` chain to the root
3. Extract only `user` and `assistant` role messages
4. Concatenate text content

### Where to Place

Extract all `conversations-*.json` files and place in:
```
data/openai/
├── conversations-000.json
├── conversations-001.json
├── ...
└── conversations-005.json
```

**Note**: `shared_conversations.json` is metadata-only and is skipped by the parser.

---

## Google Gemini / MyActivity

Google Gemini conversations are **NOT** exported directly. Instead, use **Google Takeout** to export your entire activity, including Gemini chats. This is stored in the **MyActivity** section, **not** a dedicated "Gemini" folder.

### Step-by-step

1. Go to [Google Takeout](https://takeout.google.com)
2. Click **Deselect All** (start fresh)
3. Scroll down and check **Google Gemini** or **Bard** (depending on your account)
   - If you don't see it, try searching "Gemini" or "AI Overviews"
   - Alternative: Check under **Compute/LLM activities** if Gemini isn't listed
4. Click **Next Step**
5. Choose export frequency:
   - **Export once** (recommended for initial setup)
   - Choose file format: **ZIP** (compressed)
   - Archive size: typically **1–5 GB per year**
6. Click **Create export**
7. Google emails a download link (usually within 2–48 hours)
8. Download and extract the ZIP

### Finding MyActivity HTML Files

After extracting the Takeout ZIP, Gemini conversations are in:

```
Takeout/
└── Google Gemini/           # If available
    ├── MyActivity_Work.html     (if categorized)
    ├── MyActivity_Personal.html (if categorized)
    └── ... (other categories)
```

OR, if not categorized:

```
Takeout/
└── Google Gemini/
    └── MyActivity.html          # All conversations in one file
```

### File Format

Gemini Takeout exports as **HTML**, not JSON. The HTML is flat with this structure:

```html
<div class="outer-cell">
  <div class="header-cell">Oct 20, 2024, 3:45:22 PM</div>
  <div class="outer-cell">
    <div class="inner-cell">
      <div class="cell-divider"></div>
      <text>Prompted</text>
    </div>
    <!-- User message -->
    <div>Your message text...</div>
  </div>
  <div class="outer-cell">
    <!-- AI response -->
    <div>Gemini's response...</div>
  </div>
</div>
```

The parser extracts:
1. Timestamps from `.header-cell` using regex: `MMM D, YYYY, H:MM:SS (AM|PM)`
2. Groups messages if they're <30 minutes apart (multi-turn conversations)
3. Separates user from assistant by the "Prompted" label

### Where to Place

If you have **separate files** (Work/Personal):
```
data/
├── MyActivity_Work.html
└── MyActivity_Personal.html
```

If you have **one combined file**:
```
data/
└── MyActivity.html
```

The parser handles both — just update the script invocation:

```bash
# Separate files
python spike_gemini_parser.py data/MyActivity_Work.html work
python spike_gemini_parser.py data/MyActivity_Personal.html personal

# Single file
python spike_gemini_parser.py data/MyActivity.html all
```

### Common Issues

**Problem**: "I don't see Google Gemini in Takeout"  
**Solution**: 
- Try searching "Gemini" or "Bard" in Takeout's search bar
- Check under **Apps** → **Google AI** or **Google Cloud**
- Ensure your Google account has Gemini/Bard history (some older accounts may not)

**Problem**: "MyActivity.html is empty"  
**Solution**:
- You likely haven't used Gemini/Bard enough to generate history
- Check if your Takeout export completed fully (check email)
- Ensure you're exporting the correct time range (default is all time)

**Problem**: "HTML is too large to parse"  
**Solution**:
- Split the `MyActivity.html` into separate work/personal files manually, or
- Increase Python's timeout in the parser

---

## Putting It All Together

After exporting from all three sources, your `data/` directory should look like:

```
data/
├── conversations.json                    # Claude
├── MyActivity_Work.html                  # Google (if separated)
├── MyActivity_Personal.html              # Google (if separated)
└── openai/
    ├── conversations-000.json
    ├── conversations-001.json
    ├── ...
    └── conversations-005.json
```

Then run the parsers:

```bash
cd /path/to/chat-distillation-pipeline

python spike_claude_parser.py
python spike_gemini_parser.py data/MyActivity_Work.html work
python spike_gemini_parser.py data/MyActivity_Personal.html personal
python spike_openai_parser.py

python process_all.py
python analyze.py
```

---

## Privacy & Security

⚠️ **All data stays local**
- Raw exports in `data/` are **git-ignored** (never committed)
- Processed summaries in `output/` are also **git-ignored**
- Only commit source code and prompts to GitHub
- Qwen inference runs on your machine (no cloud uploads)

To ensure privacy:
```bash
# Verify data/ and output/ are ignored
git status

# Encrypt-at-rest if needed
gpg --symmetric data/conversations.json
```

---

## Troubleshooting Exports

| Issue | Solution |
|-------|----------|
| Takeout stuck on "Preparing" | Wait 1–2 days, check spam folder for email |
| Claude export is empty | Ensure you're logged in; check if app is working |
| OpenAI export very small | Some accounts may have limited export permissions |
| Gemini HTML unreadable | Try exporting again; some corruption can occur with 5GB+ files |

For further help, check the platform's official documentation:
- [Claude Help](https://support.anthropic.com)
- [OpenAI Help](https://help.openai.com)
- [Google Takeout Help](https://support.google.com/accounts/answer/3024190)
