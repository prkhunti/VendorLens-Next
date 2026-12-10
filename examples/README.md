# Synthetic local example

Run `vendorlens init` to create the bundled synthetic case. It contains shared
credentials, an unlimited liability clause and a going-concern phrase. The
fixed rules produce four findings, including missing assurance evidence.

Run `vendorlens review vendorlens-case.json --output vendorlens-output` to inspect
the risk register and suggested remediation. Nothing is approved or executed.
Use another output directory for each run. Do not commit real supplier inputs or
reports; the default names are ignored by Git.
