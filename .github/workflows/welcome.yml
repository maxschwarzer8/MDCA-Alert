name: Send Welcome Email

on:
  repository_dispatch:
    types: [new-subscriber]
  workflow_dispatch:
    inputs:
      target_email:
        description: "Test on one active subscriber email (leave blank for catch-up batch)"
        required: false
        default: ""
      send_all_existing:
        description: "Send one-off welcome/sample email to ALL existing active subscribers"
        type: boolean
        required: false
        default: false

jobs:
  send-welcome:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4

      - name: Set up Python
        uses: actions/setup-python@v5
        with:
          python-version: "3.11"

      - name: Install dependencies
        run: pip install -r requirements.txt

      - name: Run welcome emailer
        env:
          SUPABASE_URL: ${{ secrets.SUPABASE_URL }}
          SUPABASE_SERVICE_ROLE_KEY: ${{ secrets.SUPABASE_SERVICE_ROLE_KEY }}
          GMAIL_USER: ${{ secrets.GMAIL_USER }}
          GMAIL_PASSWORD: ${{ secrets.GMAIL_PASSWORD }}
          WEBHOOK_PAYLOAD: ${{ toJson(github.event.client_payload) }}
          TARGET_EMAIL: ${{ inputs.target_email }}
          SEND_ALL_EXISTING: ${{ inputs.send_all_existing }}
        run: python welcome.py
