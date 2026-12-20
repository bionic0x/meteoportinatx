# Software release preflight / aceptación de releases

Manual, read-only gate. No tag creation, release write, automatic deployment, permission or ruleset change. Run from main with the exact full candidate SHA, stable version and the three successful main-push run IDs (unified CI, Pages, backend parity). The preflight checks repository, workflow identity, SHA, event, conclusion and attempt; verifies internal version metadata; independently reconstructs the source manifest and checks the public origins. The candidate must be reachable from main. The run is not an attestation of scientific skill or durable operation.

If main or a public origin has advanced, current-origin checks must fail rather than treating historical evidence as current. A past candidate may have an archived acceptance cut, but must not be presented as the current deployed SHA. Keep exact dated receipts and never move a published tag.

Only after green preflight does the workflow print a GitHub release-form link pinned to the exact SHA. The owner reviews the receipts and explicitly publishes. This draft intentionally does not introduce contents: write or new approval environments. Automated write/publication requires a separately reviewed authorization boundary, not a bypass through PR code.

ES: El control es de solo lectura y no publica ni etiqueta. Comprueba SHA completo, identidad de CI, versión interna, manifiesto reconstruido, ambos orígenes y frescura. Si la punta o los despliegues cambian, no extrapolar la paridad. La publicación continúa siendo una acción explícita del titular.
