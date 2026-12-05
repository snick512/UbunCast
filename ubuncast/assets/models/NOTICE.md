# Bundled speech model

`bd.rnnn` is Gregor Richards' beguiling-drafter voice model (2018-08-30),
from [rnnoise-models](https://github.com/GregorR/rnnoise-models).
It targets voice (including non-speech human sounds) against recording noise.

Source revision: `6c2c1301c30a6be5ddf93704a693f4956ce2aa55`.
Source file: `beguiling-drafter-2018-08-30/bd.rnnn`.
SHA-256: `ae3f7411e1e6a884f839a4a145c394408398f09854dbc1216ee02faafc98a17b`.

The model repository's author states that its model data is non-creative and
not subject to copyright; that statement excludes its README and tools.
Only the unmodified model data is bundled here. No upstream tool or README
is redistributed. UbunCast's application code is MIT licensed, © 2026 Tyeme
Clifford; this model retains its upstream status.

Inference uses FFmpeg's native `arnndn` implementation of RNNoise.
[RNNoise](https://github.com/xiph/rnnoise) is a recurrent-network speech
suppression algorithm developed by Jean-Marc Valin / Xiph.Org; its separate
library uses the BSD 3-Clause license and is not bundled in UbunCast.
FFmpeg is installed separately and retains its own license.

The `.rnnn` text model format is specific to this FFmpeg filter. Modern
RNNoise binary model files cannot be substituted directly.
