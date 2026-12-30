# calibre-providers

Metadata providers for [Calibre-Web-NextGen](https://github.com/new-usemame/Calibre-Web-NextGen). They follow the format of [CWA's community repository](https://github.com/crocodilestick/cwa-metadata-providers), one folder per provider, and are tested with both.

| Provider | What it does |
|---|---|
| [`livelib`](providers/livelib/provider.py) | Recognises issues of Russian magazines from file names such as `Diletant_012027_kinoknight.pdf`, and gets them from [LiveLib](https://www.livelib.ru). Knows «Дилетант»; another magazine is one more entry in `MAGAZINES`. Only the issues on the first page of the series are found, which includes the newest three |

## Install

- **NextGen** loads every module in `cps/metadata_provider/`: copy `provider.py` into the image as `/app/calibre-web-automated/cps/metadata_provider/livelib.py`.
- **CWA 5** loads it from `/config/metadata_providers/livelib.py`.

`livelib` marks its results as exact with `confidence_score = 1.0`. The automatic fetch at import needs a catalog that accepts this, because the file name and the title of an issue have little in common. The search on a book's edit page works anyway.

## Test

```sh
scripts/make_stub.sh <catalog>/cps/services/Metadata.py /tmp/stub
PYTHONPATH=/tmp/stub:providers/livelib python -m pytest providers/livelib
```

The tests use saved pages and no network.
