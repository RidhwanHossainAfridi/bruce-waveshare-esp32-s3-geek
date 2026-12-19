# Bruce Portable Web Remote (Stored on MicroSD `/BruceRemote/`)

Control any **ESP32 / Waveshare ESP32-S3-GEEK** running **Bruce** firmware from any connected PC or laptop — with a live mirrored screen, D-pad & keyboard shortcuts, clickable menus, brightness/color controls, and interactive serial CLI.

## Two Ways to Run (Both Included)

### Option 1: Zero-Install Single File (Chrome / Edge / Brave / Opera)
No Python or server required:
1. Open **`bruce-remote-standalone.html`** directly in Chrome, Edge, Brave, or Opera.
2. Click **Connect USB Serial** and choose your ESP32-S3 port (`COMx` / `/dev/ttyACM0` / `/dev/cu.usbmodem...`).

*(Note: If you opened the file via Bruce's `Files → Mass Storage` USB drive mode, copy `bruce-remote-standalone.html` to your PC or leave it open in your browser tab, press `Esc` on the dongle to exit Mass Storage back to USB Serial, then click **Connect USB Serial**.)*

### Option 2: Local Python Bridge (Any Browser — Firefox, Safari, Mobile LAN)
Works on Windows, macOS, and Linux (`pyserial` required: `pip install pyserial`):
- **Windows**: Double-click **`start_bruce_remote.bat`**
- **macOS / Linux**: Run **`./start_bruce_remote.sh`**
- **Share with your phone/tablet on Wi-Fi**:
  ```bash
  python server.py --host 0.0.0.0 --port 8765
  ```
  Then open `http://<your-PC-IP>:8765` on your phone.

## Keyboard Shortcuts
- `Arrows` or `WASD`: Prev, Next, Up, Down
- `Enter` or `Space`: Select (OK)
- `Esc` or `Backspace`: Back / Escape
- `PageUp` / `PageDown`: Previous / Next Page

## Screenshots

![Bruce Local Web Remote Dark Mode](../../media/waveshare-s3-geek/screenshot-remote-dark.png)

![Bruce Local Web Remote Light Mode — SD Card Browser](../../media/waveshare-s3-geek/screenshot-remote-light.png)

![Bruce Standalone WebSerial HTML Remote](../../media/waveshare-s3-geek/screenshot-webserial-standalone.png)
