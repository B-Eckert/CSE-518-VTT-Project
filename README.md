# 518 VTT Prototype

A browser-based virtual tabletop for the 2014 edition of Dungeons \& Dragons. The VTT is locally hosted, but can be accessed by other players via an open port.

### How to Use the Platform

#### Start the VTT

Open a terminal in the project folder and run the launcher with Python 3.11 or newer.

```sh
python start.py
```

Use `py -3 start.py` on Windows or `python3 start.py` on macOS or Linux if needed. The launcher installs the required image package if needed and opens the tabletop at [http://127.0.0.1:5180/](http://127.0.0.1:5180/). Leave the terminal open during play. Use the same browser profile and address to return to your campaign.

#### Invite players

To host on a private local network, run `python start.py --host 0.0.0.0 --port 5180`. Open the table using the host computer’s local network address, such as `http://192.168.1.40:5180/`. Choose **Invite players**, enter a name, and share the generated link with that player. Each link works once and expires after 24 hours.

#### Build an encounter

1. In **Actors**, choose **Create character** for the guided builder or **Import statblock from SRD** to add a monster. For example, search for **Goblin**, open its record, and choose **Import statblock**.
2. Choose **Place** to put a token on the map. The DM can double-click a token to edit it or assign its **Controller**. Shift+double-click opens its character sheet or statblock.
3. Use **Set up initiative** to select combatants and start an encounter. Select an attacker, hover over a creature and press **T** to target it. Use **Shift+T** to toggle additional targets. Open **Actions** to choose an attack or spell.
4. For an area spell, choose **Place area**, position the template, review the targets, and confirm. Press **Esc** to cancel before confirmation. The DM can manage ongoing templates under **Table settings → Persistent areas**.

Right-click a token to open its HUD and manage hit points or conditions. Use **Chat \& dice** to roll dice or whisper to a player, and **Journals** to share handouts. The DM can review or undo eligible actions and export a campaign from **Table settings**.

### How the Code Is Structured

The interface runs in the browser as a javascript-powered HTML document, while Python runs the game server. The browser sends actions through an API endpoint hosted at the same URL such as moving a token or casting a spell. The server checks permissions, applies the rules, and maintains state.

|Components|Function|
|-|-|
|`start.py` and `server.py`|Start.py starts the server while server.py handles the HTTP server connections, socket management and routing as well as serving the html/js files of the frontend.|
|`commands.py`, `engine.py`, and `rules.py`|These handle the actual game rule logic such as attack rolls, saving throws, AEOs, death, initiative, et cetera. Rules controls rolls, healing/harming, dying, etc. Engine handles the logic of turn progression, taking actions/action economy, as well as control validation.|
|`builder.py` and `data/`|Run the character builder and statblock importer using the bundled SRD 5.1 records, taken from an existing Github repo with an MIT license.|
|`static/`|Contains the HTML, CSS, JavaScript, prepackaged [ai generated] art assets, and other browser controls. The frontend itself is assembled using javascript, treating maps as static backgrounds, tokens as instanced html buttons, and opening/closing menus as needed. It fetches things from the server by treating the URL as an API endpoint (i.e. sending a request to api/command to resolve a command).|
|`assets.py` and `migrations/`|Assets checks images imported from dynamic URL links and converts them to webps for the tabletop's display. It also supports the backend of uploading images from your computer as well.|
|`tests/`|Contains checks for game rules, multiplayer interactions, and browser workflows.|

Python’s built-in `http.server` serves the app, `sqlite3` saves campaigns locally, and `venv` sets up the project’s Python environment. **Pillow** is the main external Python package and handles image imports. The tests use Python’s built-in `unittest` and **Playwright** for browser workflows.

### AI Use Statement
This program was made with the use of ChatGPT's 6.2 Astra model. The specifications, details, and features within were specified and laid out by myself. The paper accompanying this project had no use of AI in its pages whatsoever, and was entirely written by me.

