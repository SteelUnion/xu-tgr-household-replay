# Xu-TGR household offline replay and measurement example

Version 1.0.0 by Yuanfu Xu. See LICENSE for the MIT terms and CITATION.cff for attribution.

## Run the synthetic example

Use CPython 3.11 or later with the standard library and a writable temporary
directory. The local check used CPython 3.14.4 on Windows. No package
installation, account, network service, or model is needed.
Keep all directory names intact, including the Chinese characters.
Open a terminal in the directory containing example.py and run

~~~sh
python -I -S -B example.py
~~~

To keep an HTML replay, choose an output name that does not already exist.

~~~sh
python -I -S -B example.py example.html
~~~

Open the resulting local file in a browser with JavaScript enabled.
The replay interface and README are in Chinese. The calculator test runner
writes its status to standard error. Standard output contains a JSON summary.

## What to check

The example runs five calculator tests and two synthetic slide movements.
It uses a simulated clock at 15 ticks per second. The movements end at ticks
36 and 72. With the example threshold of 10 mm, the first stroke falls short
and the second exceeds the threshold. A third item never triggers.

~~~json
{"synthetic": true, "events": 7, "observed": 2, "hits": 1, "missing": 1, "conditional_pct": 50}
~~~

The denominator contains only the two observed movements. The example also
checks that the rate is undefined when there are no eligible observations.
The synthetic threshold, inputs, and timings apply only to this example.
The package omits the full household environment, model sessions, host
settlement, and research trial records. It cannot reproduce the full trials
or establish the performance of a model. Use only the built-in synthetic inputs.
