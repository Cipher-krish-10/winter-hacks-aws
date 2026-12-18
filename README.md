# winter-hacks-aws
# Secret Santa, Sorted

A serverless Secret Santa web app built on AWS for Winter Hacks 2026 (WeMakeDevs x AWS). It handles exclusion rules, keeps assignments private without requiring accounts, and repairs the circle when someone drops out without reshuffling everyone else.

**Live App:** https://winter-hacks-aws-rfktzg.amplify.app

---

## How It Works

1. **Create a group** with a budget, participant names + wishlists, and optional exclusions (e.g., `Alice,Bob`).
2. **Run the draw** to generate a valid single cycle respecting all exclusions.
3. **Share private links**- each person gets a unique token URL (`?token=...`) that only shows their own match and wishlist.
4. **Handle dropouts cleanly** - if someone leaves after the draw, the backend repairs the cycle with either a direct `giver -> receiver` stitch or a 2-swap so at most 1–2 assignments change.

---

## Architecture

- **Frontend:** Static HTML/CSS/JS hosted on **AWS Amplify**
- **API:** **Amazon API Gateway** (HTTP API, CORS enabled, `default` stage)
- **Compute:** **AWS Lambda** (Python) running the constraint solver, SHA-256 token hashing, and dropout repair
- **Database:** **Amazon DynamoDB** using single-table design

### DynamoDB Schema

Everything for a group shares the same Partition Key (`GROUP#<id>`) so reads don't require joins, while separate Sort Keys allow atomic updates via `TransactWriteItems`:

- `PK = GROUP#<id>`, `SK = META` - group name, budget, status
- `PK = GROUP#<id>`, `SK = USER#<name>` - participant wishlist
- `PK = GROUP#<id>`, `SK = ASSIGN#<giver>` - assigned receiver
- `PK = TOKEN#<sha256_hash>`, `SK = LOOKUP` - maps a secret token directly to `group_id` and `user` without storing raw tokens or scanning the table

---

## API Endpoints

Base URL: `https://fsosrpyen8.execute-api.ap-southeast-2.amazonaws.com/default`

- `POST /groups` — creates a group and returns private token links
- `POST /groups/{group_id}/draw` — runs the constraint solver and saves assignments atomically
- `GET /match/{token}` — looks up the caller's match and wishlist from their hashed token
- `POST /groups/{group_id}/dropout` — removes a participant and repairs affected assignments (`stitch` or `2-swap`)

---

## Project Structure

winter-hacks-aws/
├── backend/
│   ├── lambda_function.py   # API routes, DynamoDB reads/writes, token hashing
│   └── solver.py            # Draw generator & minimal-perturbation dropout repair
├── frontend/
│   ├── index.html           # Single-page UI
│   └── package.json         # Build script to copy index.html into dist/ for Amplify
└── README.md
