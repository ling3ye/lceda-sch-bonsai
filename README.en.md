# lceda-sch-bonsai v1.9.0

[中文](README.md) | **English**

An Agent Skill that draws and beautifies schematics in **JLCEDA EDA Pro** (嘉立创 EDA 专业版) through its official desktop CLI (`LCEDA-Pro`). It supports [read-only capture of a specified page, snapshot comparison and component-island checks](references/snapshots.md), as well as offline circuit explanation, functional grouping and ownership corrections in the current project. See the [copy-and-try examples](evals/reading.md).

Layout goals: functional blocks, dashed frames with a top-left title, waterfall layout ordered by complexity, and pagination by function when the circuit gets complex.

All CLI calls go through the adapter `scripts/eda.py`. New schematics are drawn from the circuit design you provide; when beautifying an existing schematic it **changes presentation only, never connections** — the netlists before and after must match pin by pin. Verified independent test projects support single-page local edits and [functional multi-page drawings](references/paging.md) in one flat schematic. Each page is checked on reopen against the complete project netlist.

> Most reference documents and acceptance records linked below are written in Chinese.

## Read-only operation and retry limits

Install an isolated, read-only runtime. Place inputs at the project root or under .bonsai. After a completed run, a distinct design can start a new run in the same directory if no project remains. Earlier records are archived. Reservations follow the real project directory across changes to input names, HOME and task IDs. The host controls execution, access and total cost. See [limits](references/limits.md).

## Create a project in the current workspace

After preview and review, `build` creates `<directory-name>.eprj3` directly in the working directory. Pass `--project-dir "$PROJECT_DIR"` to choose the directory and optionally `--name` for the file stem. Existing `docs/` files are preserved. The editor initializes the design files there and reopens the same path after saving. Existing projects and design directories block creation. Previews, build logs and subsequent edit logs can live under `.bonsai/` in the workspace. See the [build example](references/new-drawing.md).

## Draw from pin connections

Follow the [short workflow](references/topology.md). Use `library` to fetch selected supplier IDs and pin geometry, `prepare` to expand a per-part pin table, then `recognize --summary` to check groups and unresolved items. The layout engine uses connectivity and available space. Project requirements can independently specify parts, measurement nets, connections, values and DNP options.

The [EEPROM pin table](evals/drawing/eeprom-pins.json) and [power management board](evals/drawing/linear.json) are separate regression fixtures. New drawings use the same rules across chip families. See the [EEPROM export after reopening](evals/drawing/eeprom.png).

## Automatic layout review

The model prepares an [electrical baseline](references/electrical.md) from the project sources. Run `python3 "$SKILL_DIR/scripts/schematic.py" auto .bonsai/input/design.json .bonsai/input/library.json` to preview, review, build and reopen a new drawing. No key setup or manual approval file is required. The program recomputes all checks before writing. See [review limits](references/panel.md). The examples below refer to the development repository.

#嘉立创EDA AI生态热身赛

## Power schematic regression example

![AXP2101: five switching regulators, feedback and auxiliary rails, exported from JLCEDA EDA Pro after save and reopen](evals/drawing/axp2101.png)

The program recognizes branches from real library pinouts and pin-by-pin connections. The chip fans out in its original pin order; the five switching regulators sit in one frame. The first three columns read along input decoupling, switch node and inductor; thin lines below the outputs mark the sense nets and the actual feedback pins. The fifth rail keeps its divider midpoint. This sample is used for layout regression and has **not** been electrically validated.

```sh
python3 scripts/eda.py --check
python3 scripts/schematic.py recognize evals/drawing/axp2101.json evals/drawing/axp-library.json
python3 scripts/schematic.py preview evals/drawing/axp2101.json evals/drawing/axp-library.json --out "$HOME"/bonsai-results/pmic
python3 scripts/schematic.py verify evals/drawing/axp2101.json evals/drawing/axp-library.json --after evals/drawing/axp-readback.json
```

See the [input and combination rules](references/topology.md) and the [dual-sample acceptance record](evals/topology.md). For supported topologies, declare functional sheets and key components or allow automatic partitioning on overflow. Ambiguous complex nets are listed as pending items first.

## Repeated indicator channels

![Eight-channel indicator circuit exported from JLCEDA EDA Pro after reopen](evals/drawing/eight.png)

The new version renders repeated channels with one set of functional frames, marking input, current limiting and indication. Every midpoint keeps an independent net name; continuous supply and ground rails keep only the necessary identifiers. Real save-and-reopen verification covers both the single-channel and eight-channel cases. See [reproduction steps and limits](evals/release.md).

```sh
python3 scripts/eda.py --check
python3 scripts/schematic.py --help
python3 scripts/schematic.py preview evals/drawing/eight-widths.json evals/drawing/library.json --out "$HOME"/bonsai-results/demo
python3 scripts/schematic.py verify evals/drawing/eight-widths.json evals/drawing/library.json --after evals/drawing/eight-readback.json
```

Previews go to a fresh directory; open `preview.svg` inside it. The last command re-checks a sanitized readback sample. None of these commands create or modify any project.

## Status

Current version **v1.9.0** (2026-12-23). Legacy USB-C and crystal symbols can now share pages with their functional circuits. Use `sheet-check SPEC LIB` to inspect assignments and port evidence. See [upgrade eligibility](references/limits.md) for failed first previews in v1.8.0. Project started 2026-12-16. Originally named sch-beauty; renamed on 2026-12-22 — the old name is preserved in development records and historical acceptance notes. Rounds 01–14 each delivered a scoped implementation. The real migration in round 14 is limited to a newly created fixed-indicator test project.

| Area | Status |
|---|---|
| Offline analysis | Host reads net tables, explains and groups; Python verification plus one-shot undoable project corrections, see [reproduction steps](evals/README.md) |
| Rule documents (`SKILL.md`, `references/`) | Drafts in place, including human-drawing style |
| Packing algorithm (`scripts/pack.py`) | Implemented: waterfall, row-based and functional-band modes; 8 offline tests pass |
| EDA adapter (`scripts/eda.py`) | Query interfaces and active sessions, read-only invoke on a specified page. New single-page creation verified on 4.1.128, see [acceptance record](evals/stage2.md) |
| Snapshot comparison & component islands | Verified on real single-page solid-wire and dual-label versions, see [samples and boundaries](evals/stage2.md) |
| Measurement & preview | Real bounding boxes, dedup of existing frames, grid shifts, locked-area avoidance. Simulated move order with boundary re-check when a design is given |
| Single-page composition | Groups ICs, ports, switches, signal passives, supplies and feedback paths, arranges blocks, saves and reopens for verification |
| Indicator template drawing | New single-page indicator branches and 1–8 channel arrays from explicit designs and library mappings, verified pin by pin, see [notes](references/new-drawing.md) |
| Cross-page | Two-page port semantics verified, bidirectional pin tracing, missing-port/scope/missing-page interception; [identity-preserving migration of a fixed indicator module](references/paging.md), see [stage-4 acceptance](evals/stage4.md) |
| Local writes | Frames, titles, whole-block moves on a specified project; coaxial dual-label signals converted to solid wires. See [operation boundaries](references/layout.md) and [stage-3 acceptance](evals/stage3.md) |

## Directory

```text
SKILL.md            trigger words, workflow, hard rules
references/         offline analysis, appearance spec, blocking, human-drawing style, paging, wire-width classes, acceptance checklist
scripts/            groups / corrections / eda / capture / compare / islands / measure / pack / emit / lint / draw / build / paging
tests/              offline tests for grouping, corrections, snapshots, islands and packing
evals/              test cases
docs/               development records
```

## Installation

Run `python3 scripts/eda.py --check` at startup. Requires Python 3.10+ and [JLCEDA EDA Pro](https://lceda.cn/page/download) 4.1.128 or later. Startup and pre-write checks use only the local installation. They stop if the CLI is missing, the version is unknown or too old, the app and CLI versions disagree when both are available, or headless mode is unsupported.

By default the [edit session is selected](references/drawing.md#编辑会话) by the full `.eprj3` path: live editing when the target is already open, background headless editing when it is not open or is newly created. Only background sessions created by the current run are closed. After the startup check, offline analysis no longer touches the client or the network.

```bash
# Unzip into the host skill directory; save any existing version aside first,
# and make sure no old version remains in the target directory
unzip -n lceda-sch-bonsai-1.9.0.zip -d ~/.workbuddy/skills
chmod -R a-w ~/.workbuddy/skills/lceda-sch-bonsai
```

In the source repository every `git commit` auto-increments the patch version. After cloning or switching machines, install the hook once at the repo root:

```bash
ln -sf ../../scripts/hooks/pre-commit .git/hooks/pre-commit
```

Skip the auto-increment with `SKIP_VERSION_BUMP=1 git commit …`; a manually changed `version` field in the same commit is kept.

If the client lives elsewhere, set the environment variable:

```bash
export LCEDA_CLI="/your/path/LCEDA-Pro"
```

## Running

Check whether the query interfaces exist in the current client version:

```bash
python3 scripts/eda.py
```

Offline tests for grouping, corrections, snapshots, islands and packing — no client needed:

```bash
python3 -m unittest discover -s tests
python3 tests/test_pack.py
node --test tests/test_*_js.js  # JS stub tests require Node.js
```

Packing demo:

```bash
python3 scripts/pack.py
```

## Design principles

- The host confirms the design and source libraries; combination templates derive grouping, relative placement and coordinates from pin-by-pin paths.
- Previews estimate footprints from library geometry and text widths; acceptance uses real read-back bounding boxes.
- Whole-page packing is computed by the program: the same input always yields the same result.
- Inside a block, draw the circuit skeleton and real wires first, then attach boundary labels, then write annotations.
- Related components stay together; isomorphic instances merge into one block.
- Correctness of connections is judged by the netlist only; images are used solely to judge readability.

## Known limitations

- The project interfaces target the JLCEDA EDA Pro desktop client only.
- BBox and title writes are verified on 4.1.128. No general rollback guarantee. Local edits require single-page, single-unit, fully connected test projects with explicit original net names, lock ranges and complete design/library evidence. Cross-page migration of a fixed module has been verified within one schematic only. Arbitrary-project migration, hierarchical scopes, hidden pins, arbitrary complex chips, automatic obstacle avoidance and arbitrary primitive lock states are unverified.
- Layout previews of existing drawings show outer frames and can simulate moves. New-drawing previews show symbol sketches, functional frames and planned wire widths; missing width classes are flagged and block the build. Arbitrary whole pages cannot be applied directly. [Wire-width classes, legend and acceptance](references/wire-width.md#执行与验收) are mandatory steps for new drawings. Class assignments come from the designer; PCB current-carrying capacity is not computed automatically.
- All 335 automated tests passed (299 Python, 8 standalone packing and 28 JavaScript). Power-schematic results: [combination acceptance](evals/topology.md). Single- and eight-channel client verification: [release acceptance](evals/release.md). Earlier cross-page results: [stage-4 acceptance](evals/stage4.md).

## License

MIT, see [LICENSE](LICENSE).
