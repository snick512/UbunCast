# Radio ducking

Ducking automatically makes room for speech by lowering a music or effects input from its normal fader level. Open **Ducking…** beside the program meters, **Mixing → Ducking…**, or **Studio settings → Ducking**. These share the same saved rules. Ducking starts disabled, including in existing profiles.

1. Enable **automatic ducking** and select a rule, or choose **Add rule**.
2. Choose **Trigger input / channel**. **Any microphone** listens to the microphones in the active scene regardless of their Main, Radio or recording assignments. You can instead choose a specific audio input, Main or recording track 2–6.
3. Choose **Input to lower**: all Audio Pads, all Video Pad soundtracks, the Playlist player, a specific input or all other audio inputs. Rules affect inputs available in the current scene; the Playlist player is available when its primary playlist is active. Saved unavailable inputs keep their identifiers.
4. Choose **Lower on**. **All routes / recording channels** follows the target input everywhere it plays. A specific output or recording track lowers only that mix.
5. Set the **Ducked level change**, threshold and timing, then **Apply**. You can apply ducking changes during streaming or recording. The live feedback shows the saved rule's trigger level and gain reduction; editing controls takes effect after Apply.

| Example | Trigger | Input to lower | Lower on |
| --- | --- | --- | --- |
| Speak over every jingle, even with the microphone on track 2 | Any microphone | All Audio Pads | All routes / recording channels |
| Lower one pad bank on track 3 and keep it full level elsewhere | A selected microphone | The selected Audio Pad input | Recording track 3 only |
| Lower playlist music for the radio audience | Any microphone | Playlist player | Radio |
| Use a channel containing several presenters as the sidechain | Recording track 2 | All Audio Pads | All routes / recording channels |
| Lower music in video and the virtual microphone | A selected microphone | Playlist player | Main |

**Main** includes RTMP, local recording track 1, replay and the UbunCast audio cable. **Radio** feeds both Icecast destinations. Tracks 2–6 need six-track recording enabled to be saved. **Headphone monitor** and **Pad / playlist local playback** are separate routes; a pad using local playback follows the local route even when headphone monitoring is also enabled. Ducking never adds or changes route assignments.

## Levels and radio timing

| Setting | Starting value | Effect |
| --- | --- | --- |
| Ducked level change | −18 dB | Lowers the target 18 dB from its normal source-fader level. Range: −60 to 0 dB. |
| Speech threshold | −36 dBFS | Starts ducking when the trigger's RMS level reaches this value. Set it above idle room noise and below quiet speech. |
| Attack | 15 ms | Smoothly reaches the selected reduction after speech is detected. |
| Hold between words | 300 ms | Keeps music lowered during short speech pauses. |
| Volume recovery | 700 ms | Smoothly returns to the normal fader level after the hold. |
| Speech release margin | 6 dB | Allows speech to fall this far below the threshold before starting the hold, avoiding rapid switching. |

**Restore radio timing** resets these six values while preserving the trigger, target and route selections. A higher threshold helps if room noise keeps the music lowered. A longer hold or recovery prevents music from rising between phrases. A lower threshold catches quiet speech. A shorter attack clears space sooner; all gain changes remain smooth and stereo-linked.

Detection uses the existing 48 kHz audio clock and 5 ms RMS windows after source processing, gain and mute, before ducking and master gain. It measures the louder stereo channel, so opposite polarity channels cannot cancel the trigger. **Any microphone** uses the loudest microphone detector rather than summing their noise. Channel triggers sum their assigned, unmuted inputs, excluding inputs the rule lowers. With a channel trigger, **All other audio inputs** means inputs outside that channel. A trigger input never lowers itself. If the chosen channel contains only the target inputs, it has no remaining speech sidechain and does not trigger.

Source mute prevents new triggers; existing ducking recovers after its hold. Muting a target still silences it. Manual faders retain their values, with ducking applying an additional reduction while needed. Several rules affecting the same input and route use the deepest reduction instead of adding reductions. Disabled or removed rules fade back to the normal level using their recovery time, without an extra hold. Moving a rule to another target or route releases its previous assignment while the new assignment starts.

Rules are stored in the existing private JSON preferences and edited through the dashboard. No new audio capture, codec, service, plugin, database or model is needed. Direct source caption feeds continue hearing their original input; captions listening to Main or Radio hear the corresponding ducked mix. Desktop ducking applies to the studio mix; independent mobile-feed recordings keep the original phone audio.
