# Instant Pot Local for Home Assistant

> **Credit:** this project is a fork of
> [instantpot-local](https://github.com/gkfabs/InstantPot) by
> **Fabien Carrion ([@gkfabs](https://github.com/gkfabs))**, who worked out the
> Instant Pot's local protocol and wrote the library that does all of the
> communication with the pot. This fork adds a Home Assistant integration around
> that library. Both are licensed under the [GNU GPL v3](LICENSE).

Monitor and control the 2018 **Instant Pot Smart WiFi** over your own network,
with no cloud and no account. Setup happens in the Home Assistant interface.

> **Status: not yet tested with a real pot.** The integration is tested against
> a simulated one. This is an unofficial project, not affiliated with Instant Pot.

## What you get

| Entity | Notes |
|---|---|
| State | Standby, preparing, delayed start, cooking, pressure, half change, keep warm |
| Program | Rice, soup, manual and so on |
| Cook, pressure and warm time | In minutes. Whether these count down is not confirmed |
| Error, burn warning, lid | |
| Cancel cooking | Button |
| Sound | Switch for the pot's beeps |

Delay time, sauté heating, yogurt done and two raw temperature values are also
there, but off by default. The unit of the raw temperatures is not known.

The pot is checked every 15 seconds. If it stops answering, its entities become
unavailable until it answers again.

Good uses include a phone notification when cooking ends, a warning for a burn
alert, and cancelling from another room.

### Starting a cook

The `instantpot_local.start_cooking` action starts a program. It is refused until
you turn on **Allow Home Assistant to start cooking** in the integration's
options, and it does nothing unless the pot is in standby.

```yaml
action: instantpot_local.start_cooking
data:
  config_entry_id: YOUR_ENTRY   # pick the pot in the visual editor to fill this in
  program: manual
  cook_time: 10        # minutes, 1 to 1440
  pressure: high       # low or high
  adjust: normal       # less, normal or more
  keep_warm: true
  delay_time: 30       # optional, minutes to wait first
```

If Home Assistant reports that the pot did not confirm a command, check the pot:
the command may have arrived even though the reply was lost.

**This turns on a heater.** The integration does not check that there is food or
liquid in the pot, or that the lid and valve are set correctly. Have someone with
the pot when it starts.

### Example: tell me when it's done

```yaml
triggers:
  - trigger: state
    entity_id: sensor.instant_pot_state
    from: [cooking, pressure]
    to: [keep_warm, standby]
actions:
  - action: notify.notify
    data:
      message: The Instant Pot has finished.
```

## Supported devices

Only the 2018 Instant Pot Smart WiFi, which the library was written for. Newer
Wi-Fi models that use the Instant Connect app are not supported.

## Known limitations

- Custom multi-step programs, stored timers and the pot's clock can't be set.
- A pot that is registered with the maker's cloud can't be used until it is reset.
- A stage the library can't name is shown as unknown.

## Security

- **Treat the pot's key like your Wi-Fi password.** The pot's design makes the key
  directly from the Wi-Fi name and password. Someone who gets the key, for example
  from an unencrypted Home Assistant backup, could test guesses at the password.
- **Someone already on your network could do the same** by imitating the pot during
  login. A long, random Wi-Fi password makes such guessing impractical. A separate
  network for smart devices, with its own password, limits the damage.
- The fixed keys and older encryption in the library are the pot's own and can't be
  changed. The constants are the same for every pot and are not personal secrets.

## Before you start

1. **Block the pot's internet access on your router, and keep it blocked.** The
   library's author found that a pot that has been online can switch to a mode
   that refuses local control until it is factory reset.
2. Allow Home Assistant to reach the pot on TCP port 6444 and UDP port 6445.
3. Give the pot a fixed IP address on your router. Home Assistant also tries to
   notice a changed address by itself.

## Pair the pot with your Wi-Fi

This is done once, from a computer, because the computer has to join the pot's own
setup network. The full background is in the
[library documentation](docs/LIBRARY.md).

1. While you are still online, install the command-line tool. It needs
   [uv](https://docs.astral.sh/uv/):

   ```bash
   uv tool install --python 3.13 git+https://github.com/alecthorne/ha-instantpot-local
   ```

   On an Intel Mac, add `--with "cryptography<49"`, because newer versions of that
   package have no ready-made build for it.
2. Factory reset the pot. This erases its old Wi-Fi settings and Secret Key. In
   standby, hold **Pressure Level** for at least 10 seconds, then wait for a Wi-Fi
   network named `Instant_Pot_...` to appear.
3. Join the computer to that network, then run:

   ```bash
   instantpot-local provision --ssid "YOUR WIFI NAME"
   ```

   It asks you to choose a Secret Key (at least 6 letters and numbers) and for
   your Wi-Fi password.
4. Rejoin your normal Wi-Fi.

## Install

1. In HACS, open **Custom repositories** and add
   `https://github.com/alecthorne/ha-instantpot-local` as an **Integration**.
2. Download **Instant Pot Local** and restart Home Assistant.
3. Go to **Settings > Devices & services > Add integration** and choose
   **Instant Pot Local**.
4. Leave the address empty to search for the pot, or enter its IP address.
5. Enter the Wi-Fi name and password you paired it with. The pot's local key is
   made from these. Home Assistant stores the key, not the password.

Requires Home Assistant 2026.10.4 or newer.

## Remove

Open the integration in **Settings > Devices & services**, choose **Delete** from
its menu, then remove it in HACS and restart Home Assistant. This deletes the
stored key. It does not change the pot.

## If something goes wrong

- **The pot refused the key.** Check the Wi-Fi name and password. If they are
  right, the pot may have been online: block its internet access, reset it and
  pair it again.
- **The address changed.** Use **Reconfigure** on the integration.
- **Reporting a problem.** Attach the diagnostics download. It leaves out the key
  and the pot's addresses.

## Development

The library stays in `instantpot_local/`, unchanged from the original. HACS only
installs files inside `custom_components`, so the integration carries a copy. After
updating the library, run `scripts/sync_vendor.sh`; a test checks that they match.

```bash
pip install -r requirements_test.txt
pytest                       # integration, against a simulated pot
python -m unittest discover  # library
```
