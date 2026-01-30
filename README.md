# Polymarket-Kalshi Arbitrage Bot

A Discord bot that monitors prediction markets on Polymarket and Kalshi, identifies arbitrage opportunities, and sends alerts to your Discord channel.

## Features

- **Cross-platform monitoring**: Fetches markets from both Polymarket and Kalshi
- **Automatic market matching**: Pairs similar markets across platforms using fuzzy matching
- **Arbitrage detection**: Identifies profitable opportunities with configurable thresholds
- **Discord integration**: Rich embeds with market links, prices, and profit calculations
- **Slash commands**: Control the bot directly from Discord

## Project Structure

```
poly-kalshi-arb/
├── config/
│   ├── __init__.py
│   └── settings.py          # Configuration management
├── src/
│   ├── __init__.py
│   ├── clients/
│   │   ├── __init__.py
│   │   ├── polymarket.py     # Polymarket API client
│   │   └── kalshi.py         # Kalshi API client
│   ├── arbitrage/
│   │   ├── __init__.py
│   │   ├── matcher.py        # Market matching logic
│   │   └── detector.py       # Arbitrage opportunity detection
│   ├── discord_bot/
│   │   ├── __init__.py
│   │   └── bot.py            # Discord bot and commands
│   └── models/
│       ├── __init__.py
│       └── market.py         # Data models
├── .env.example              # Environment template
├── .gitignore
├── market_mappings.json      # Manual market pair mappings
├── requirements.txt
├── main.py                   # Entry point
└── README.md
```

## Getting Started

### 1. Set up Python environment

```bash
cd /path/to/Poly-Kalshi-Arb
python3 -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Configure environment variables

```bash
cp .env.example .env
```

Edit `.env` with your credentials:

```env
DISCORD_BOT_TOKEN=your_discord_bot_token_here
DISCORD_CHANNEL_ID=your_channel_id_here
KALSHI_API_KEY_ID=your_kalshi_api_key_id
KALSHI_PRIVATE_KEY_PATH=./kalshi_private_key.pem
SCAN_INTERVAL_SECONDS=300
MIN_ARB_THRESHOLD_PERCENT=2.0
MONITOR_CATEGORIES=politics,crypto,sports
```

### 3. Get your API credentials

#### Discord Bot

1. Go to https://discord.com/developers/applications
2. Click "New Application" and give it a name
3. Go to the "Bot" section and click "Add Bot"
4. Copy the bot token and add it to your `.env` file
5. Go to "OAuth2" → "URL Generator"
6. Select scopes: `bot` and `applications.commands`
7. Select permissions: `Send Messages`, `Embed Links`
8. Copy the generated URL and open it to invite the bot to your server
9. Copy the channel ID where you want alerts (right-click channel → Copy ID)

#### Kalshi

1. Create an account at https://kalshi.com
2. Complete identity verification (required for API access)
3. Go to Settings → API
4. Generate a new API key pair
5. Download the private key (`.pem` file) and save it to your project directory
6. Add the API Key ID to your `.env` file

**Note:** The bot uses the Elections API at `https://api.elections.kalshi.com/trade-api/v2`

#### Polymarket

- **Read-only access**: No API key required! The Gamma API is public.
- **For trading** (future enhancement): Create account at polymarket.com and generate API credentials

### 4. Run the bot

```bash
python main.py
```

You should see output like:
```
2024-01-15 10:30:00 | INFO     | __main__ | Starting Polymarket-Kalshi Arbitrage Bot
2024-01-15 10:30:00 | INFO     | __main__ | Monitoring categories: ['politics', 'crypto', 'sports']
2024-01-15 10:30:01 | INFO     | src.discord_bot.bot | Logged in as YourBot#1234
```

## Discord Commands

| Command | Description |
|---------|-------------|
| `/status` | Show bot status, last scan time, and current settings |
| `/scan` | Trigger an immediate market scan |
| `/watchlist` | Show currently monitored market pairs |
| `/set-threshold <percent>` | Adjust minimum arbitrage alert threshold |
| `/add-pair <poly_id> <kalshi_id>` | Manually add a market pair mapping |

## How Arbitrage Detection Works

The bot detects three types of opportunities:

### 1. Cross-Platform Lock (YES/NO)
If you can buy YES on Polymarket and NO on Kalshi for less than $1 total, you're guaranteed profit regardless of outcome.

**Example:**
- Polymarket YES: 45¢
- Kalshi NO: 52¢
- Total cost: 97¢ → Guaranteed 3¢ profit (3.1%)

### 2. Reverse Lock (NO/YES)
Same as above but reversed—buy NO on Polymarket and YES on Kalshi.

### 3. Same-Side Spread
When the same outcome (e.g., YES) is priced differently across platforms, indicating a potential opportunity if you can trade on both.

## Manual Market Mapping

For reliable arbitrage detection, you can manually map markets that refer to the same event. Edit `market_mappings.json`:

```json
{
  "mappings": {
    "polymarket_condition_id_1": "KALSHI-TICKER-1",
    "polymarket_condition_id_2": "KALSHI-TICKER-2"
  }
}
```

Or use the `/add-pair` command in Discord.

## Configuration Options

| Variable | Default | Description |
|----------|---------|-------------|
| `SCAN_INTERVAL_SECONDS` | 300 | Time between automatic scans (5 minutes) |
| `MIN_ARB_THRESHOLD_PERCENT` | 2.0 | Minimum profit % to trigger an alert |
| `MONITOR_CATEGORIES` | politics,crypto,sports | Comma-separated list of categories |

## Logs

The bot writes logs to both stdout and `bot.log` in the project directory.

## Troubleshooting

### Bot not responding to commands
- Ensure the bot was invited with `applications.commands` scope
- Try re-syncing commands by restarting the bot

### Kalshi authentication failing
- Verify your private key file path is correct
- Ensure the key hasn't expired (regenerate if needed)
- Check that your Kalshi account is fully verified

### No markets found
- Some categories may have limited active markets
- Try adjusting `MONITOR_CATEGORIES` in your `.env` file

## Disclaimer

This bot is for informational purposes only. Prediction market trading involves risk. Always do your own research and never trade more than you can afford to lose. The authors are not responsible for any financial losses incurred from using this software.
