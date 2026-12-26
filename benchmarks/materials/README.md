# Materials inventory

`materials.inventory` checks a saved version 1 inventory. The four cases
reuse the outline inputs for `velocity`, `stacking`, `revision` and `missing`.
The candidate is a JSON object with source passages, measurements, figures
and questions. See the [velocity example](../../tests/fixtures/materials.json).

Each source line must be recoverable with the right file and one-based line
number. An observation is a tuple of line, quantity, method, value as written
and unit. A measurement must identify the passage on its own line. IDs must
be unique. Filenames and captions must stay together. The two stacking cases
change the mean result from 9 to 3 and leave the median at 5. The missing
passband case expects a question identifying the field or its source line.

The expectations in [suite.py](suite.py) are independent of the application's
parser. Missing-field checks use simple phrase matching. This first version
does not score arbitrary prose, the usefulness of a question, the correctness
of calculations or stable IDs between revisions.
