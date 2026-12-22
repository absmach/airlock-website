"""Product pages and shared components for the Airlock site."""

from html import escape

import visuals

repo = "https://github.com/absmach/airlock"
nav = [
    ("Platform", "/platform/"),
    ("Providers", "/providers/"),
    ("Security", "/security/"),
    ("About", "/about/"),
    ("Docs", "/docs/"),
]


def links(items):
    return "".join(f'<a href="{url}">{name}</a>' for name, url in items)


def footer():
    groups = [
        (
            "Airlock",
            nav[:3]
            + [
                ("Model gateway", "/security/#gateway"),
                ("Session demo", "/#architecture"),
            ],
        ),
        (
            "Developers",
            [
                ("Quick start", "/docs/#quick-start"),
                ("Documentation", "/docs/"),
                ("HTTP API", "/api/"),
                ("Loom integration", "/docs/loom-integration/"),
            ],
        ),
        (
            "Open source",
            [
                ("About", "/about/"),
                ("Contribute", "/docs/contributing/"),
                ("Changelog", "/docs/changelog/"),
                ("Report a vulnerability", "/docs/security/"),
            ],
        ),
    ]
    return "".join(
        f"<div><small>{title}</small>{links(items)}</div>" for title, items in groups
    )


def cards(items):
    return (
        '<div class="cards">'
        + "".join(
            f'<a href="{url}"><span aria-hidden="true">→</span>{visuals.icon(symbol)}<strong>{name}</strong><p>{body}</p></a>'
            for symbol, name, body, url in items
        )
        + "</div>"
    )


def chapter(label, title, body, anchor=""):
    tone = (
        " paper"
        if label
        in {
            "Overview",
            "Abstract Machines",
            "Deployment checks",
            "Operations",
            "Admission",
        }
        else ""
    )
    return f'''<section class="chapter{tone}" id="{anchor or label.lower().replace(" ", "-")}">
      <div class="wrap"><div class="label">{label}</div><h2>{title}</h2>{body}</div></section>'''


def choices(items):
    tabs, panels = [], []
    for i, (name, body) in enumerate(items):
        tabs.append(
            f'<button type="button" aria-pressed="{str(i == 0).lower()}">{name}</button>'
        )
        panels.append(f'<div class="choice" {"" if i == 0 else "hidden"}>{body}</div>')
    return f'<div class="choices"><div class="switch">{"".join(tabs)}</div>{"".join(panels)}</div>'


def layers(labels):
    # Exploded schematic with a distinct central layer for each page.
    drawing = ""
    for i, label in reversed(list(enumerate(labels))):
        y = 81 + i * 95
        color = "#ffb629" if i == 1 else "#a5a9ae"
        drawing += f'''<g transform="translate(165 {y})" stroke="{color}" stroke-linejoin="round">
        <path d="M-138 0v15L0 82l138-67V0" fill="{"#6b4a12" if i == 1 else "#11141a"}"/>
        <path d="M-138 0L0-67 138 0 0 67Z" fill="{"#2a1f0a" if i == 1 else "#11141a"}"/>
        <path d="M0 67v15M-120 0 0-58 120 0 0 58Z" fill="none" stroke-opacity=".45"/>
        <path d="M138 0H178" stroke-dasharray="3 3"/><circle cx="138" r="3" fill="{color}"/>
        <text x="188" y="5" stroke="none" fill="{color}">{label}</text>'''
        for x in range(-2, 3):
            for z in range(-2, 3):
                active = (
                    (i == 0 and x == z == 0)
                    or (i == 1 and (x == 0 or z == 0))
                    or (i == 2 and abs(x) == abs(z))
                )
                drawing += f'<path transform="translate({(x - z) * 21} {(x + z) * 10})" d="M-17 0 0-8 17 0 0 8Z" fill="{color if active else "none"}" opacity="{1 if active else 0.28}"/>'
        drawing += "</g>"
    return f'''<svg class="layers" viewBox="0 0 520 370" role="img" aria-label="{" / ".join(labels)}">
      <path d="M27 81V271M303 81V271M165 14V350" stroke="#76787a" stroke-dasharray="3 6"/>{drawing}</svg>'''


# Each hero illustration is followed by a diagram section with a short key.
diagrams = {
    "Platform": (
        "platform",
        "Three layers, one session.",
        [
            (
                "Host application",
                "Decides who may start a session and keeps the durable records.",
            ),
            (
                "Airlock",
                "Tracks the session, runs commands and requests cleanup when the owner exits.",
            ),
            (
                "Provider",
                "Creates the Pod, microVM, Machine or service that isolates the work.",
            ),
        ],
    ),
    "Providers": (
        "providers",
        "One runner, four providers.",
        [
            (
                "Runner",
                "Gives your application the same session interface whichever provider is behind it.",
            ),
            (
                "Provider",
                "Starts one workspace per session and sets the isolation boundary.",
            ),
            (
                "Your choice",
                "Network filtering, resource limits and recovery differ. Compare them below.",
            ),
        ],
    ),
    "Security": (
        "security",
        "What sits outside the guest.",
        [
            (
                "Guest",
                "Generated code, prompts and workspace files stay inside this boundary. Treat them all as untrusted.",
            ),
            (
                "Gateway",
                "The route to configured models. It checks every call against the active attempt.",
            ),
            ("Model key", "Held on the server side, where guest code cannot read it."),
        ],
    ),
    "Standalone server · Preview": (
        "api",
        "One controller, three connections.",
        [
            ("Atom", "Authorizes each tenant operation before Airlock acts on it."),
            ("Fly Machine", "Runs the guest workspace for the session."),
            (
                "Ledger",
                "Records session state locally so a lost reply can be recovered.",
            ),
        ],
    ),
}


def hero(label, title, summary, action, url, visual):
    explainer = ""
    if label in diagrams:
        artwork, heading, key = diagrams[label]
        notes = "".join(
            f"<div><dt>{name}</dt><dd>{body}</dd></div>" for name, body in key
        )
        explainer = chapter(
            "At a glance",
            heading,
            f'<div class="explainer"><div class="plate">{visual}</div><dl>{notes}</dl></div>',
            "diagram",
        )
        visual = f'<div class="exhibit"><div class="instrument {artwork}" aria-hidden="true"></div></div>'
    return f'''<section class="subhero"><div class="wrap split">
      <div><div class="label">{label}</div><h1>{title}</h1><p>{summary}</p>
      <div class="actions"><a class="primary" href="{url}">{action} <span>→</span></a></div></div>
      {visual}</div></section>{explainer}'''


def terminal(label, code, output=""):
    return f'<div class="terminal"><small>{label}</small><pre><code>{escape(code)}</code></pre><samp>{escape(output)}</samp></div>'


def rows(items):
    return (
        '<div class="rows">'
        + "".join(
            f"<div><h3>{name}</h3><div>{body}</div></div>" for name, body in items
        )
        + "</div>"
    )


def platform():
    return (
        hero(
            "Platform",
            "One runner.<br><em>Your runtime.</em>",
            "Airlock runs agent workloads on the infrastructure you choose. Your application decides who can start a session. Airlock manages its lifetime and routes every command to the provider behind it.",
            "Watch a session",
            "/#architecture",
            layers(["Host application", "Airlock", "Provider"]),
        )
        + chapter(
            "Overview",
            "Who owns each decision?",
            rows(
                [
                    (
                        "Your application",
                        "Authenticate the user and authorize an attempt. Record its identity before provisioning so that a worker restart leaves a record to reconcile. Your host also sets spending limits and retains unresolved cleanup requests.",
                    ),
                    (
                        "Airlock.Runner",
                        "Validate the provider configuration, allocate a workspace and track the process that owns it. Execute commands, stream output and transfer files through the same interface across providers.",
                    ),
                    (
                        "Execution provider",
                        "Create the Pod, microVM, Machine or service. The provider and its environment determine which network and resource constraints actually hold.",
                    ),
                    (
                        "Reaper and sweeper",
                        "The reaper requests cleanup when the owner exits. Where supported, a sweeper recovers abandoned resources after worker loss. Preserve the original identity until the provider confirms termination.",
                    ),
                ]
            )
            + '<a href="/docs/session-lifecycle/">Read the session lifecycle →</a>',
        )
        + chapter("Session lifecycle", "What if the owner exits?", visuals.lifecycle())
        + chapter(
            "Deployment",
            "Where does Airlock run?",
            choices(
                [
                    (
                        "Embedded library",
                        """<h3>Inside your application</h3><p>Start Airlock alongside the application that owns identity, authorization and durable records. Validate the adapter before accepting work. The library starts no management listener.</p>"""
                        + terminal(
                            "Application supervisor",
                            ":ok = Airlock.Runner.validate_configuration!()\nchildren = [MyApp.Repo, Airlock.Supervisor, MyAppWeb.Endpoint]",
                        )
                        + '<a href="/docs/#run-a-build-on-kubernetes">Build on Kubernetes →</a>',
                    ),
                    (
                        "Gateway only",
                        """<h3>On a separate node</h3><p>Enable the model gateway or egress listener explicitly. A node running without the runner omits the reaper and sweeper. Reserve this configuration for nodes that never open or attach sessions.</p>"""
                        + terminal(
                            "Supervisor child", "{Airlock.Supervisor, runner: false}"
                        )
                        + '<a href="/security/#gateway">Explore the gateway →</a>',
                    ),
                    (
                        "HTTP preview",
                        """<h3>Behind an HTTP API</h3><p>The standalone application runs one controller with a dedicated state volume. Atom authorizes tenant requests and Fly Machines runs the guest. Keep management services unreachable from the workspace.</p><a href="/api/">Explore the preview API →</a>""",
                    ),
                ]
            ),
        )
        + chapter(
            "With Loom",
            "Workflows that survive a crash.",
            "<p>Loom coordinates agents, tools and human decisions as one durable workflow. Airlock runs the untrusted steps. Follow a single step between them.</p>"
            + visuals.loom_flow()
            + '<a href="/docs/loom-integration/">Read the integration guide →</a>',
            "loom",
        )
        + chapter(
            "Workloads",
            "What can you build?",
            cards(
                [
                    (
                        "terminal",
                        "Coding agents",
                        "Import a disposable workspace, run a build and export the changes into a fresh directory for review.",
                        "/docs/#workspace-transfers",
                    ),
                    (
                        "flow",
                        "Workflow workers",
                        "Let Loom coordinate admission, recovery and capacity while Airlock runs each attempt.",
                        "/docs/loom-integration/",
                    ),
                    (
                        "meter",
                        "Metered model calls",
                        "Reserve a spending limit before forwarding a request and capture reported usage in a durable ledger.",
                        "/docs/host-ledger/",
                    ),
                ]
            ),
        )
    )


providers = [
    (
        "Kubernetes",
        "kubernetes",
        "Kubernetes with Kata Containers",
        "Airlock requests <code>kata-qemu</code> by default. On a node configured with Kata Containers and QEMU, each session Pod runs in a VM with its own guest kernel.",
        "Check the RuntimeClass handler on every node pool. Compare CPU and memory against Pod and kubelet state. Test NetworkPolicy with your cluster’s CNI on each worker pool.",
        "Transfer the Lease on attachment. A DELETE can still be pending. Retain the Pod UID and Lease identity.",
    ),
    (
        "Firecracker",
        "firecracker",
        "KVM microVM",
        "Linux workers where you manage the kernel, image and host network.",
        "Offline guests have no interface. Networked guests need TAPs, host firewall rules and the proxy. Verify systemd scope limits on the live monitor.",
        "Sweep the original run directory on the same host. Recovered handles support inspection and cleanup only.",
    ),
    (
        "Fly Machines",
        "fly-machines",
        "Machine per session",
        "Managed compute and the standalone HTTP preview.",
        "Compare the recorded size against the started Machine. Port filtering allows destinations beyond a host allowlist. Preview ports can be public.",
        "Retain the app and Machine identities before deletion. Reconcile under a lease and confirm the original app is absent.",
    ),
    (
        "Northflank",
        "northflank",
        "Service per session",
        "Teams already deploying services through Northflank.",
        "Verify the infrastructure and completed deployment plan. Proxy variables are voluntary and preview ports may be public.",
        "Serialize writers externally and set an expiry. There is no sweep for abandoned services. Reconcile by project and service instance.",
    ),
    (
        "Host",
        "#try-the-library-locally",
        "Local process",
        "Fixed commands and trusted test fixtures on a development machine.",
        "Commands inherit your account permissions and host network. Never pass generated code or untrusted files to this adapter.",
        "Use a disposable workspace. Local teardown provides no durable proof of termination.",
    ),
]


provider_marks = {
    "Kubernetes": "kubernetes",
    "Firecracker": "firecracker",
    "Fly Machines": "fly",
    "Northflank": "northflank",
    "Host": "laptop",
}


def provider_page():
    panels = []
    for name, slug, boundary, fit, controls, recovery in providers:
        url = "/docs/" + slug + ("" if slug.startswith("#") else "/")
        panels.append(
            (
                visuals.glyph(provider_marks[name], 'class="mark"') + name,
                f'<div class="boundary"><div>{visuals.glyph(provider_marks[name], 'class="badge"')}<h3>{boundary}</h3><p>{fit}</p></div>{visuals.stack(name)}</div>'
                + rows(
                    [
                        ("Verify", controls),
                        ("Recovery", recovery),
                    ]
                )
                + f'<a href="{url}">Read the {name} guide →</a>',
            )
        )
    return (
        hero(
            "Providers",
            "Choose your<br><em>runtime.</em>",
            "The same runner can start a local process or a dedicated microVM. Compare what each adapter can verify, how traffic leaves the guest and what survives a worker restart.",
            "Compare providers",
            "#compare",
            '<img class="layers" src="/provider-map.svg" alt="The runner routes a session to Kubernetes, Firecracker, Fly Machines or Northflank">',
        )
        + chapter(
            "Provider explorer", "Where will your code run?", choices(panels), "compare"
        )
        + chapter(
            "Kubernetes runtime",
            "What runs inside a Pod?",
            choices(
                [
                    (
                        "Kata default",
                        '<h3>One guest kernel per session</h3><p>Airlock sets the Pod’s <code>runtimeClassName</code> to <code>kata-qemu</code>. The cluster must already have the matching handler installed. Airlock checks the admitted Pod’s class name. Operators verify that the handler actually starts a VM.</p><a href="/docs/kubernetes/#local-kata-check">Run the local Kata check →</a>',
                    ),
                    (
                        "Other runtimes",
                        '<h3>The cluster chooses the implementation</h3><p>Configure <code>runtime_class</code> for your cluster. For example, AKS can provide Kata through <code>kata-vm-isolation</code>. With <code>runtime_class: nil</code>, an ordinary Pod can share the node kernel and Airlock reports <code>isolated: false</code>.</p><a href="/docs/kubernetes/">Read the deployment checklist →</a>',
                    ),
                    (
                        "Docker",
                        '<h3>Where Docker fits</h3><p>Airlock includes a Dockerfile for building workspace images. Its local Kubernetes tests also use Docker to run a disposable kind cluster. The library has no standalone Docker runner. For trusted local commands, the Host adapter runs processes directly under your account.</p><a href="/docs/kubernetes/#disposable-local-cluster">Explore the test cluster →</a>',
                    ),
                ]
            ),
            "runtime",
        )
        + chapter(
            "Admission",
            "Require what the workload needs.",
            """<div class="split"><div><p>Ask Airlock to check provider capabilities before admitting a session. If the workload needs destination filtering, require <code>:restricts_egress</code> as well as isolation. Fly Machines and Northflank declare that restriction unavailable.</p><p>Verify enforcement on the target deployment. The provider matrix records the local tests and the checks still needed for each runtime.</p><a href="/docs/provider-matrix/">Review the evidence →</a></div>"""
            + terminal(
                "config/config.exs",
                "config :airlock, Airlock.Runner,\n  required_capabilities: [\n    :isolated,\n    :restricts_egress\n  ]",
            )
            + "</div>",
        )
        + chapter(
            "Extensions",
            "Bring your own provider.",
            cards(
                [
                    (
                        "code",
                        "Provider callbacks",
                        "Implement the runner contract for provisioning, command execution and cleanup.",
                        "/docs/providers/",
                    ),
                    (
                        "signal",
                        "Guest protocol",
                        "Connect a workspace agent over WebSocket and handle command streams.",
                        "/docs/guest-protocol/",
                    ),
                    (
                        "tests",
                        "Contract tests",
                        "Run the shared contract suite against a disposable workspace.",
                        "/docs/providers/#test-from-a-consumer",
                    ),
                ]
            ),
        )
    )


def security():
    return (
        hero(
            "Security",
            "Limit what<br><em>agents reach.</em>",
            "Treat generated code, prompts and workspace files as untrusted. Airlock separates the authority to request a model call from the credential used to make it.",
            "Explore the threat model",
            "/docs/architecture/",
            '<img class="layers" src="/gateway.svg" alt="The gateway keeps the model key outside the guest boundary">',
        )
        + chapter(
            "Model gateway",
            "Call models. Keep the key.",
            "<p>The agent holds a temporary token. The provider key stays on the server, and the gateway decides call by call whether to use it.</p>"
            + visuals.gateway_flow(),
            "gateway",
        )
        + chapter(
            "Authorization",
            "What can a token do?",
            choices(
                [
                    (
                        "Running",
                        "<h3>Make multiple calls for one attempt</h3><p>An attempt is one execution of a job. Its token identifies that attempt. On every call the gateway checks the signature and age, then asks your application whether the attempt is active. The host can also require the token to match the current lease generation.</p>",
                    ),
                    (
                        "Reassigned",
                        "<h3>Retire the previous worker’s token</h3><p>If another worker takes over, the host can advance its lease generation. With fencing enabled, the old token no longer matches even if the job is still running. The host must supply an authoritative generation.</p>",
                    ),
                    (
                        "Streaming",
                        "<h3>Stop relaying an unauthorized response</h3><p>After the response headers arrive, Airlock rechecks authorization every 30 seconds by default. Revocation can cut a stream short even after an HTTP 200. Delivered bytes and charges can remain.</p>",
                    ),
                ]
            )
            + '<a href="/docs/#gateway-limits-and-revocation">Check token and stream limits →</a>',
        )
        + chapter(
            "Outbound traffic",
            "And everything else it connects to?",
            choices(
                [
                    (
                        "Listed host",
                        visuals.policy(True)
                        + '<div class="verdict"><small>Egress proxy</small><strong class="yes">Allowed</strong></div><p>The proxy checks the name against your allowlist, then checks the addresses it resolves to before connecting.</p>',
                    ),
                    (
                        "Unlisted host",
                        visuals.policy(False)
                        + '<div class="verdict"><small>Egress proxy</small><strong class="no">Blocked</strong></div><p>The proxy rejects a destination outside the allowlist. It only sees traffic that is routed through it, so your deployment network must enforce that route. An agent that can connect directly can bypass it.</p>',
                    ),
                ]
            )
            + '<a href="/docs/architecture/#egress-by-name-and-by-resolved-address">Explore the egress checks →</a>',
            "egress",
        )
        + atom()
        + chapter(
            "Deployment checks",
            "Before you accept untrusted work.",
            rows(
                [
                    (
                        "Identity",
                        "Bind authorization to the active attempt. Keep the signing key with the host and verify revocation against authoritative state. Test what happens when ownership changes.",
                    ),
                    (
                        "Network",
                        "The proxy checks names and resolved addresses. Verify that direct traffic cannot bypass it and that guests cannot reach management services. Test denied destinations in the actual deployment.",
                    ),
                    (
                        "Workspace",
                        "Use a disposable destination for exports. Treat returned files as untrusted data and review them before a host tool opens or runs them.",
                    ),
                    (
                        "Usage",
                        "Reserve the worst-case cost before forwarding. Treat missing usage as unknown. Keep the reservation until the host can reconcile the report.",
                    ),
                    (
                        "Termination",
                        "Record stop intent outside the worker. A pending stop needs reconciliation. Only release capacity once you have the evidence required by your provider.",
                    ),
                ]
            )
            + '<a href="/docs/architecture/#residual-exposure">Review residual exposure →</a>',
        )
        + chapter(
            "Disclosure",
            "Report a vulnerability privately.",
            '<p>Keep suspected escapes, credential leaks and cross-session access out of public issues. The security policy explains how to reach a maintainer and what to include in a private report.</p><a href="/docs/security/">Read the reporting policy →</a>',
        )
    )


def api():
    endpoints = [
        (
            "POST",
            "",
            "create",
            "Reserve a session with an empty JSON object and an Idempotency-Key. Poll the returned ID until ready.",
        ),
        (
            "GET",
            "/receipt",
            "create",
            "Recover a lost create reply with the original Idempotency-Key. A 404 leaves the outcome uncertain. Do not retry creation on that basis.",
        ),
        (
            "GET",
            "/{id}",
            "read",
            "Read the current state of a session in the caller’s tenant.",
        ),
        (
            "POST",
            "/{id}/exec",
            "exec",
            'Send an Idempotency-Key and JSON such as <code>{"argv":["cat","hello"]}</code>. Inspect exit_code, output_base64 and truncated. Combined output is limited to 65,536 bytes before encoding.',
        ),
        (
            "PUT",
            "/{id}/workspace",
            "upload",
            "Replace the workspace with an uncompressed tar archive up to 4 MiB. Supply an Idempotency-Key and application/x-tar.",
        ),
        (
            "GET",
            "/{id}/workspace",
            "download",
            "Download an uncompressed tar archive up to 6 MiB. Treat its contents as untrusted. Invalid trees can return 422.",
        ),
        (
            "GET",
            "/{id}/receipt",
            "read",
            "Look up a command or upload using its original Idempotency-Key. A receipt records state without returning output or replaying the operation.",
        ),
        (
            "DELETE",
            "/{id}",
            "stop",
            "Cancel active work and request termination. Poll after a 202 response. A 200 confirms completion.",
        ),
    ]
    operations = "".join(
        f"<details><summary><code>{method}</code> /v1/sessions{suffix}</summary><small>Atom · airlock.{action}</small><p>{body}</p></details>"
        for method, suffix, action, body in endpoints
    )
    return (
        hero(
            "Standalone server · Preview",
            "Sessions<br><em>over HTTP.</em>",
            "One Airlock instance manages Fly Machines sessions with a dedicated state volume. Atom authorizes each tenant operation. The service ships separately from the embedded library.",
            "Server setup",
            "/docs/server/",
            '<img class="layers" src="/http-service.svg" alt="Airlock authorizes the client through Atom, controls a Fly Machine and keeps a local ledger.">',
        )
        + chapter(
            "Request simulation", "Recover a lost create reply.", visuals.http_flow()
        )
        + chapter(
            "API reference",
            "Session operations.",
            '<p>Use an Atom bearer token. Include Content-Length for requests with bodies. Query parameters and encoded bodies are unsupported. Keep the X-Request-Id for audit correlation.</p><div class="operations">'
            + operations
            + '</div><a href="/openapi.yaml">Open the OpenAPI specification →</a>',
        )
        + chapter(
            "Smoke test",
            "Run the preview locally.",
            '<div class="split"><p>The smoke test runs the service with disposable settings and a local Fly simulator. It checks TLS, the state volume and offline recovery without creating a billable Machine.</p>'
            + terminal(
                "Local checks · repository root",
                "make test-server\nmake server-image\n./server/smoke.sh",
                "Requires Docker, curl, jq and openssl",
            )
            + "</div>",
        )
        + chapter(
            "Operations",
            "Planning for restarts.",
            rows(
                [
                    (
                        "Health checks",
                        "GET /health/live checks the listener. GET /health/ready checks controller and ledger readiness. Health checks require no Atom token.",
                    ),
                    (
                        "Lost replies",
                        "Keep original operation keys private. Read receipts before deciding how to recover. A timeout can leave the outcome unknown even after a guest executed a command.",
                    ),
                    (
                        "Guest traffic",
                        "The preview allows outbound web and DNS traffic. Keep privileged services on a separate network and qualify the image, provider and policy before accepting untrusted work.",
                    ),
                ]
            )
            + '<a href="/docs/server/#recovery-and-preview-limits">Review recovery and limits →</a>',
        )
    )


def about():
    return (
        hero(
            "About Airlock",
            "Why we built<br><em>Airlock.</em>",
            "An agent that can run a build can also read files, reach the network and spend money on model calls. We built Airlock to give developers control over those permissions for each job.",
            "View on GitHub",
            repo,
            '<img class="about-iris" src="/iris.webp" alt="Closed mechanical iris">',
        )
        + chapter(
            "Abstract Machines",
            "Who’s behind Airlock?",
            '<div class="about-story"><p>Airlock is open source from <a href="https://www.absmach.eu/">Abstract Machines ↗</a>, the team behind Loom, Atom, FluxMQ and Magistrala. We use it in our own products, <a href="/#built-with">Atomic and Clara</a>. It’s available under the Apache 2.0 license.</p><p>Your application owns the decisions about identity, spending and recovery. You choose the infrastructure that isolates each job. Under the hood, an Elixir runner supervises sessions and a small Rust agent runs commands inside remote workspaces.</p></div>',
        )
        + chapter(
            "Agentic AI",
            "What an agent needs to do real work.",
            "<p>A plan that survives a crash, a safe place to run and permission to act. We build an open-source tool for each. Use one on its own, or connect them.</p>"
            + visuals.trio(),
            "agentic-ai",
        )
        + chapter(
            "Development",
            "Follow the work.",
            "<p>This site covers the 0.2.0-dev development snapshot. The standalone service is in preview. Check the changelog for upgrade steps and the roadmap for work still under review.</p>"
            + cards(
                [
                    (
                        "history",
                        "Changelog",
                        "Track compatibility, dependency and recovery changes since v0.1.0.",
                        "/docs/changelog/",
                    ),
                    (
                        "map",
                        "Roadmap",
                        "See which runtime checks have been completed and which need live environments.",
                        "/docs/roadmap/",
                    ),
                    (
                        "license",
                        "License",
                        "Read the terms for using and distributing Airlock.",
                        "/LICENSE",
                    ),
                ]
            ),
        )
        + chapter(
            "Community",
            "Get involved.",
            rows(
                [
                    (
                        "Propose a change",
                        'Discuss significant changes in an issue, work on a topic branch and add a regression test. Review the project’s sign-off requirements. <a href="/docs/contributing/">Contribution guide →</a>',
                    ),
                    (
                        "Report a bug",
                        'Include the runtime, revision, provider and a small example with invented data. Remove private identifiers and credentials. <a href="/docs/support/">Support guide →</a>',
                    ),
                    (
                        "Disclose privately",
                        'Keep potential vulnerabilities out of public issues and CI logs. <a href="/docs/security/">Security contacts →</a>',
                    ),
                ]
            ),
        )
    )


pages = {
    "platform": ("Platform", platform),
    "providers": ("Execution providers", provider_page),
    "security": ("Security", security),
    "api": ("HTTP API preview", api),
    "about": ("About Airlock", about),
}


def atom():
    return f"""<section class="partner atom" id="atom"><div class="wrap split">
      <div><div class="label">Identity and access</div><h2>Give every agent <em>an identity.</em></h2>
      <p>A sandbox limits what an agent can reach. <a href="https://atom.absmach.eu">Atom</a>, our open-source identity and access service, settles who the agent is and what it may do.</p>
      <ul class="ticks"><li><b>Identity</b> Its own account, separate from the person who started it.</li><li><b>Credentials</b> Scoped tokens and certificates you can revoke.</li><li><b>Policies</b> Roles and rules for each tenant, resource and action.</li><li><b>Audit</b> A record of who did what.</li></ul>
      <p>Airlock’s HTTP service checks with Atom before it acts on any session request. It caches no grants, so revoking access applies from the next request.</p>
      <div class="actions"><a class="secondary" href="/docs/server/#configure-atom">Configure Atom →</a><a class="secondary" href="https://atom.absmach.eu">Meet Atom ↗</a></div>
      <p class="note">The HTTP service is in preview. If you embed the library, your application makes these decisions with any identity system you like.</p></div>
      {visuals.atom_access()}</div></section>"""


def loom():
    return f"""<section class="partner" id="loom"><div class="wrap split">
      <div><div class="label">Better together</div><h2>Orchestrate with Loom.<br><em>Contain with Airlock.</em></h2>
      <p>Building an agentic application takes both halves. <a href="https://loom.absmach.eu">Loom</a> runs the workflow: agents, tools, retries and human approvals, with state that outlives a crash. Airlock gives the risky steps a sandbox, a budgeted path to models and an end.</p>
      <div class="actions"><a class="primary" href="/platform/#loom">See how they connect <span>→</span></a><a class="secondary" href="https://loom.absmach.eu">Meet Loom ↗</a></div>
      <p class="note">Loom connects through a separate adapter package. Airlock also runs without it.</p></div>
      {visuals.loom_pair()}</div></section>"""


def built():
    """Atomic runs on Airlock. Clara has its own runner and reuses Airlock's guest agent."""
    products = [
        (
            "#9d95ff",
            "atomic",
            "Atomic",
            "Describe an app. Get an app.",
            "Atomic turns an idea into a working application. It opens an Airlock session to build each one, and the agent writing the code never holds the model key.",
            "https://atomicapp.dev/",
            "Visit Atomic ↗",
        ),
        (
            "#ff8067",
            "clara",
            "Clara",
            "An AI marketing team.",
            "Clara turns product knowledge into articles, posts and campaigns. Its sandboxes use Airlock’s guest agent to run commands and move files.",
            "https://claragtm.com/",
            "Visit Clara ↗",
        ),
    ]
    cards = "".join(
        f'<a href="{url}" style="--brand: {color}"><span class="who"><img src="/{logo}.svg" alt="">{name}</span><strong>{title}</strong><p>{body}</p><span class="go">{action}</span></a>'
        for color, logo, name, title, body, url, action in products
    )
    return chapter(
        "Our own products",
        "Used in production.",
        f'<div class="trio duo">{cards}</div>',
        "built-with",
    )


def ledger(url="/security/#gateway", action="Follow a model request"):
    states = [
        (
            "Reserve",
            0,
            10,
            0,
            "The host holds all ten demo units before the gateway forwards the request.",
        ),
        (
            "Settle",
            5,
            0,
            5,
            "The provider reports five units. The host charges once and releases the unused balance.",
        ),
        (
            "Missing report",
            0,
            10,
            0,
            "If the report never arrives, the host keeps the original hold until it can reconcile usage.",
        ),
    ]
    panels = []
    for name, available, held, spent, note in states:
        bars = "".join(
            f'<i class="{kind}"></i>' * amount
            for kind, amount in [
                ("spent", spent),
                ("held", held),
                ("available", available),
            ]
        )
        panels.append(
            (
                name,
                f"""<small>Example ledger · 10 units</small>
            <div class="units" aria-hidden="true">{bars}</div>
            <div class="balance">Available {available} &nbsp; Held {held} &nbsp; Spent {spent}</div>
            <p>{note}</p>""",
            )
        )
    return f"""<section class="wrap section split ledger">
      <div><div class="label">Model gateway</div><h2>Account for every model call.</h2>
      <p>What happens if a worker fails after the model receives a request? Explore how the example host reserves a budget and handles missing usage reports.</p>
      <a class="more" href="{url}">{action} →</a></div>
      {choices(panels)}</section>"""
