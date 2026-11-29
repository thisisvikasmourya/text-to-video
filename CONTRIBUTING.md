# Contributing

Bug reports, ideas and pull requests are welcome.

1. Fork the repository and run `./setup.sh`
2. Run the server with `uv run python server.py`
3. For interface work, also run `npm run dev` in `ui/` and open the address it prints
4. Before a pull request, run `uv run pytest` and `npm run build` in `ui/`

The tests need no network, API key or AI model. Please add one when you fix a bug.

Never commit `.env`, API keys, or videos you do not have the right to share.
By contributing you agree that your work is released under the MIT License.
