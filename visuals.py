"""Inline illustrations and selectable request sequences."""

from marks import marks

# Small line symbols for groups of navigation links.
icons = {
    "terminal": "M3 5H29V27H3ZM8 11 13 16 8 21M17 21H23",
    "flow": "M3 12H11V20H3ZM21 3H29V11H21ZM21 21H29V29H21ZM11 16H16V7H21M16 16V25H21",
    "meter": "M4 23A13 13 0 1 1 28 23ZM16 19 23 10M6 17H8M24 17H26M16 7V9",
    "code": "M10 9 3 16 10 23M22 9 29 16 22 23M19 5 13 27",
    "signal": "M2 16H7L11 7 16 26 21 9 25 16H30",
    "tests": "M5 4H27V28H5ZM10 16 14 20 23 11",
    "cube": "M16 2 28 9V23L16 30 4 23V9ZM4 9 16 16 28 9M16 16V30M10 5 22 12V19",
    "globe": "M3 16A13 13 0 1 0 29 16A13 13 0 1 0 3 16M3 16H29M16 3C8 10 8 22 16 29C24 22 24 10 16 3",
    "history": "M4 14A12 12 0 1 1 6 23M3 7V15H11M16 9V16L21 19",
    "map": "M3 7 12 3 21 7 29 3V25L21 29 12 25 3 29ZM12 3V25M21 7V29",
    "user": "M16 4A6 6 0 1 1 16 16A6 6 0 1 1 16 4M4 29C4 21 9 19 16 19S28 21 28 29",
    "laptop": "M6 6H26V21H6ZM2 26H30L27 21H5Z",
    "layers": "M16 4 29 11 16 18 3 11ZM3 17 16 24 29 17",
    "license": "M6 3H20L26 9V29H6ZM20 3V10H26M11 16H21M11 21H18",
}


def icon(key):
    return f'<svg aria-hidden="true" viewBox="0 0 32 32" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round" stroke-linecap="round"><path d="{icons[key]}"/></svg>'


def stations(nodes):
    return (
        "".join(
            f'<div class="station"><div class="component {key}" aria-hidden="true"></div><b>{label}</b></div>'
            for key, label in nodes
        )
        + '<i class="wire" aria-hidden="true"></i><i class="wire" aria-hidden="true"></i>'
    )


def trace(nodes, steps):
    """Each step names the sender and receiver by index. A red route ends in a denial."""
    buttons = ""
    captions = ""
    for i, (name, start, end, payload, detail, status) in enumerate(steps):
        buttons += f'<button aria-pressed="{str(i == 0).lower()}" data-from="{start}" data-to="{end}" data-status="{status}"><small>0{i + 1}</small>{name}</button>'
        captions += f'<div class="caption" {"" if i == 0 else "hidden"}><strong>{payload}</strong><p>{detail}</p></div>'
    return f"""<div class="trace">
      <div class="timeline">{buttons}</div>
      <div class="track">{stations(nodes)}</div>
      <div class="readout"><div>{captions}</div><button class="play">▶ Play</button></div>
    </div>"""


def gateway_flow():
    return trace(
        [("agent", "Agent"), ("gateway", "Gateway"), ("model", "Model API")],
        [
            (
                "Request",
                0,
                1,
                "Agent token",
                "The host signs a token for the current attempt. The agent sends that token and its prompt to Airlock. It has no model provider key.",
                "",
            ),
            (
                "Authorize",
                1,
                1,
                "Check the attempt",
                "Airlock verifies the token and asks the host whether this attempt still owns the work. With durable accounting enabled, the host must reserve the call before it goes upstream.",
                "",
            ),
            (
                "Forward",
                1,
                2,
                "Provider credential",
                "The gateway drops the guest token, selects the configured provider and authenticates with the server-side key. The provider receives the prompt.",
                "",
            ),
            (
                "Respond",
                2,
                0,
                "Model output",
                "The gateway relays the response to the agent and reports usage to the host. It checks authorization again during streaming.",
                "pass",
            ),
            (
                "Revoke",
                0,
                1,
                "401 · Attempt finished",
                "Now the host ends the attempt. The agent tries the same token again. The gateway rejects this new request before it reaches the provider.",
                "stop",
            ),
        ],
    )


def http_flow():
    return trace(
        [("host", "Client"), ("runner", "Airlock"), ("cloud", "Fly Machines")],
        [
            (
                "Create",
                0,
                1,
                "POST /v1/sessions",
                "Airlock asks Atom to authorize creation for this tenant. It reserves a session in the local ledger under the supplied idempotency key.",
                "",
            ),
            (
                "Provision",
                1,
                2,
                "Start a Machine",
                "The controller asks Fly to provision the workspace. A reservation can exist while the Machine is still starting.",
                "",
            ),
            (
                "Lost reply",
                1,
                0,
                "No response received",
                "Suppose the connection drops before the client receives its session ID. The Machine may already exist.",
                "stop",
            ),
            (
                "Recover",
                0,
                1,
                "GET /v1/sessions/receipt",
                "Look up the original key with the same tenant and create permission. A 404 is inconclusive. Never repeat the create solely on that basis.",
                "",
            ),
            (
                "Resume",
                1,
                0,
                "Original session ID",
                "If the ledger has a receipt, resume polling that ID until the session is ready. This lookup creates no additional Machine.",
                "pass",
            ),
        ],
    )


loom_mark = '<svg aria-hidden="true" viewBox="5 4.5 30 30" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"><path d="M9 12L20 6L31 12V26L20 33L9 26V12ZM9 12L20 19L31 12M20 19V33M9 19L20 26L31 19"/></svg>'

atom_mark = '<svg viewBox="-224 -224 448 448" fill="none" aria-hidden="true"><ellipse rx="202" ry="81" stroke="#1fb87f" stroke-width="36"/><ellipse rx="78" ry="205" stroke="#defdef" stroke-width="26"/><path d="M-202 0a202 81 0 0 0 404 0" stroke="#4aeba5" stroke-width="36"/></svg>'


def atom_access():
    """Example decisions. Status codes follow docs/server.md, Configure Atom."""
    decisions = [
        ("airlock.create", "Release agent opens a session", "Allowed", "pass"),
        ("airlock.exec", "Release agent runs the build", "Allowed", "pass"),
        ("airlock.stop", "Read-only dashboard ends a session", "403", "stop"),
        ("airlock.read", "Another tenant looks up its ID", "404", "stop"),
        ("airlock.exec", "Atom cannot give a decision", "Refused", "stop"),
    ]
    rows = "".join(
        f'<li data-s="{state}" style="--i:{i}"><code>{action}</code><span>{who}</span><b>{result}</b></li>'
        for i, (action, who, result, state) in enumerate(decisions)
    )
    return f'<div class="access"><p>{atom_mark}Atom <span>example decisions</span></p><ol>{rows}</ol></div>'


def loom_flow():
    return trace(
        [("host", "Loom"), ("gateway", "Airlock"), ("agent", "Sandbox")],
        [
            (
                "Admit",
                0,
                1,
                "Step admitted",
                "Loom decides that a workflow step may run. It records the session ID first, then asks Airlock for a sandbox.",
                "",
            ),
            (
                "Open",
                1,
                2,
                "Same session ID",
                "Airlock opens the sandbox under that ID. After a restart, Loom can look for the original session instead of starting a second one blindly.",
                "",
            ),
            (
                "Call a model",
                2,
                1,
                "Reserve, then forward",
                "The agent asks for a model. The worst-case cost is reserved in Loom before Airlock forwards the request with the server-side key.",
                "",
            ),
            (
                "Refuse",
                2,
                1,
                "Old attempt refused",
                "If the step has moved to another worker, fenced tokens stop the previous attempt from making new model calls.",
                "stop",
            ),
            (
                "Release",
                1,
                0,
                "Stop observed",
                "Loom frees the capacity once there is evidence that the original workload stopped. A stop request alone does not count.",
                "pass",
            ),
        ],
    )


def loom_pair():
    """Example workflow: Loom sequences the steps, Airlock boxes each agent."""
    steps = [
        ("Plan", "Agent", "Sandbox"),
        ("Build", "Agent", "Sandbox"),
        ("Test", "Tool", "Sandbox"),
        ("Approve", "Human", ""),
    ]
    nodes = cells = ""
    for i, (name, kind, cell) in enumerate(steps):
        nodes += f'<div class="node" style="--i:{i}"><b>{name}</b><small>{kind}</small></div>'
        cells += (
            f'<div class="cell" style="--i:{i}">{icon("cube")}<small>{cell}</small></div>'
            if cell
            else '<div class="cell you"><small>No sandbox</small></div>'
        )
    return f"""<div class="pair" role="img" aria-label="Example workflow. Loom runs plan, build, test and approve in order. Airlock gives plan, build and test a sandbox each. A person approves the result.">
      <div class="band weave"><p>{loom_mark}Loom <span>what runs next</span></p><div class="lane">{nodes}</div></div>
      <div class="band lock"><div class="lane">{cells}</div><p><img src="/mark.svg" alt="">Airlock <span>where it runs, what it reaches</span></p></div>
    </div>"""


def trio():
    """Loom and Atom each connect to Airlock. They have no direct integration."""
    products = [
        (
            "#b6a6ff",
            loom_mark,
            "Loom",
            "What runs next?",
            "Coordinates agents, tools and human approvals as one workflow. Its state outlives a crash.",
            "https://loom.absmach.eu",
            "Meet Loom ↗",
        ),
        (
            "#ffb629",
            '<img src="/mark.svg" alt="">',
            "Airlock",
            "Where does it run?",
            "Gives each job a sandbox, limits what it can reach and keeps the model key out of it.",
            "/platform/",
            "See the platform →",
        ),
        (
            "#4aeba5",
            atom_mark,
            "Atom",
            "Who may do it?",
            "Gives agents an identity, issues their credentials and manages the policies that control access.",
            "https://atom.absmach.eu",
            "Meet Atom ↗",
        ),
    ]
    cards = "".join(
        f'<a href="{url}" style="--brand: {color}"><span class="who">{art}{name}</span><strong>{question}</strong><p>{body}</p><span class="go">{action}</span></a>'
        for color, art, name, question, body, url, action in products
    )
    return f"""<div class="trio">{cards}</div>
      <dl class="joins"><div><dt>Loom + Airlock</dt><dd>An adapter package runs a workflow’s steps in Airlock sandboxes. <a href="/platform/#loom">Follow a step →</a></dd></div>
      <div><dt>Airlock + Atom</dt><dd>Airlock’s HTTP service, now in preview, asks Atom before it acts on a session request. <a href="/security/#atom">See the decisions →</a></dd></div></dl>"""


def lifecycle():
    return trace(
        [("host", "Owner"), ("runner", "Runner"), ("processor", "Provider")],
        [
            (
                "Start",
                0,
                1,
                "Session request",
                "The owner asks Airlock for a workspace. The runner checks required capabilities before provisioning.",
                "",
            ),
            (
                "Allocate",
                1,
                2,
                "Provider handle",
                "The adapter starts a workspace. Airlock tracks the session and monitors its owning process.",
                "",
            ),
            (
                "Owner exits",
                0,
                1,
                "Process down",
                "If the owner exits unexpectedly, the reaper uses its session record to request cleanup.",
                "stop",
            ),
            (
                "Stop",
                1,
                2,
                "Termination requested",
                "The adapter asks the provider to stop the original workload. An accepted request can still be pending.",
                "",
            ),
            (
                "Confirm",
                2,
                0,
                "Termination observed",
                "When provider evidence confirms the original workload is gone, the host can reconcile its records and release capacity.",
                "pass",
            ),
        ],
    )


def mark(key, attributes='class="mark"'):
    box, shapes = marks[key]
    return f'<svg aria-hidden="true" {attributes} viewBox="{box}" fill="currentColor">{shapes}</svg>'


# Layers run from the workload down. The number says how many of them sit inside
# the isolation boundary. Sources: provider-matrix.md and each provider guide.
stacks = {
    "Kubernetes": (
        [
            ("Session Pod", "kubernetes"),
            ("Kata guest kernel", "linux"),
            ("QEMU virtual machine", "qemu"),
            ("Kubernetes node", "kubernetes"),
        ],
        3,
        "Isolation boundary",
    ),
    "Firecracker": (
        [
            ("Guest process", "terminal"),
            ("Guest Linux kernel", "linux"),
            ("Firecracker microVM", "firecracker"),
            ("Linux host with KVM", "linux"),
        ],
        3,
        "Isolation boundary",
    ),
    "Fly Machines": (
        [
            ("Workspace agent", "terminal"),
            ("Fly Machine", "fly"),
            ("Fly application", "cube"),
            ("Fly organization", "layers"),
        ],
        2,
        "Isolation boundary",
    ),
    "Northflank": (
        [
            ("Workspace agent", "terminal"),
            ("Deployment instance", "northflank"),
            ("Northflank service", "cube"),
            ("Project", "layers"),
        ],
        2,
        "Boundary on Northflank cloud",
    ),
    "Host": (
        [
            ("Local command", "terminal"),
            ("Worker account", "user"),
            ("Shared kernel", "linux"),
            ("Development host", "laptop"),
        ],
        0,
        "No isolation boundary",
    ),
}


def glyph(key, attributes):
    """A project mark, or one of the line icons when no project applies."""
    if key in marks:
        return mark(key, attributes)
    return f'<svg aria-hidden="true" {attributes} viewBox="0 0 32 32" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"><path d="{icons[key]}"/></svg>'


def stack(name):
    layers, inside, note = stacks[name]
    drawing = ""
    for i, (label, key) in reversed(list(enumerate(layers))):
        kind = "work" if i == 0 else "guest" if i < inside else "outer"
        y = 62 + i * 78
        # The top plate carries the workload glyph, laid flat on its surface.
        face = (
            f'<g transform="matrix(.88 .41 -.88 .41 0 0)">{glyph("terminal", 'x="-34" y="-34" width="68" height="68"')}</g>'
            if i == 0
            else '<path class="inset" d="M-84 0 0-39 84 0 0 39Z"/>'
        )
        # Drawn from the bottom up, so the boundary goes in under its last guest layer.
        if i == (inside or 1) - 1:
            state = "safe" if inside else "open"
            edge = y + 41
            drawing += f'''<g class="edge {state}"><path d="M4 {edge} 126 {edge + 57} 248 {edge}H474"/>
              <text x="474" y="{edge - 7}" text-anchor="end">{note}</text></g>'''
        drawing += f"""<g class="slab {kind}" style="--n:{len(layers) - 1 - i}"><g transform="translate(126 {y})">
          <path class="side" d="M-112 0V13L0 65 112 13V0L0 52Z"/><path class="top" d="M-112 0 0-52 112 0 0 52Z"/>{face}
          <path class="lead" d="M112 0H138"/><circle cx="112" r="2.5"/>
          <rect class="chip" x="138" y="-17" width="34" height="34" rx="8"/>{glyph(key, 'x="145" y="-10" width="20" height="20"')}
          <text x="183" y="5">{label}</text></g></g>"""
    names = ", ".join(label for label, _ in layers)
    return f'<svg class="stack" viewBox="0 0 478 366" role="img" aria-label="{name} layers from the workload down: {names}. {note}.">{drawing}</svg>'


def policy(allowed):
    nodes = [("agent", "Guest"), ("runner", "Proxy"), ("cloud", "Host")]
    return f'<div class="track policy" data-status="{"pass" if allowed else "stop"}">{stations(nodes)}</div>'
