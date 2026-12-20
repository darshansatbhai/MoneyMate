# Database Schema and Storage

## 1. Overview
The database uses a relational model (PostgreSQL) hosted on Supabase. Every query runs on the server, and the Supabase service key never reaches the user's phone.

## 2. Tables

### 2.1 Users Table
Stores one row per Telegram user. The first message creates the row; there is no separate signup.

| Column | Type | Constraint / Default | Purpose |
| --- | --- | --- | --- |
| `id` | UUID | Primary key, `gen_random_uuid()` | Internal user id |
| `telegram_id` | BigInt | Unique, not null | Telegram account id |
| `name` | Varchar(100) | Not null | First name from Telegram |
| `created_at` | Timestamptz | Default `now()` | First use |
| `last_greeting` | Date | Nullable | Last day a daily greeting was sent |
| `greetings_enabled` | Boolean | Not null, default `true` | `/stop` and `/resume` toggle |

### 2.2 Transactions Table
Stores every expense, income, udhaar and settlement entry. There is no separate ledger table: udhaar rows use the same table, and the person name is kept in `description` as `[Name] note`.

| Column | Type | Constraint / Default | Purpose |
| --- | --- | --- | --- |
| `id` | UUID | Primary key, `gen_random_uuid()` | Transaction id |
| `user_id` | UUID | Foreign key -> `users.id`, not null | Owner of the record |
| `amount` | Numeric(12,2) | Not null, greater than zero | Amount in rupees |
| `currency` | Varchar(3) | Default `INR` | Currency code |
| `category` | Varchar(40) | Default `Other` | Food, Transport, Bills, Shopping, Health, Education, Other |
| `transaction_type` | Varchar(20) | Not null | `expense`, `income`, `lent`, `borrowed`, `settle_paid`, `settle_received` |
| `description` | Text | Nullable | User note; person name as `[Name] note` |
| `created_at` | Timestamptz | Default `now()`, indexed | Transaction date and time |
| `deleted_at` | Timestamptz | Nullable | Soft delete marker (`/undo`) |
| `chat_id` | Text | Nullable | Telegram group chat id for the trip ledger (`/trip`) |

## 3. Storage and Privacy
- Rows are filtered by the sender's `telegram_id` (or by a group's `chat_id` for trip entries), so one user cannot read another user's rows.
- Row-Level Security (RLS) is enabled; only the server-side service key can read or write rows.
- Deletes are soft: `/undo` sets `deleted_at` instead of removing the row.
- Statement images are rendered on the fly and sent to the chat; they are not stored.
- For local development the bot falls back to a small SQLite file (`bot/moneymate_local.db`), which is git-ignored.
