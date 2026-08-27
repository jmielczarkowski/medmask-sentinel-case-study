# Stakeholder clarification questions

## Anonymous answers recorded during discovery

The following is a sanitized discovery record, not approval of the prototype or its metrics. No participant names or organization identifiers are published.

1. **Observed failure modes:** a mask may fail to cover the pathology, or its boundary may be incorrect.
2. **Desired reduction:** “10x less.” The operational denominator remains unclear.
3. **Available upstream output:** only the final image and binary mask.
4. **Final owner and use:** the research team performs the final correction and uses the images for research afterward.

These answers align the POC around two reviewer-facing error families, a model-agnostic black-box input contract, and explicit researcher ownership of the final mask.

## One open follow-up that changes acceptance criteria

> Does “10x less” mean reducing the proportion of images requiring manual inspection from 100% to approximately 10%, or reducing average researcher time per case by a factor of ten?

Until answered, the product presents 10x as a stakeholder aspiration and keeps the measured 52.0% reduction in mandatory case inspection separate.

## Remaining discovery questions

1. What maximum bad-mask auto-accept rate is tolerable, and should operating thresholds vary by study, anatomy, or use case?
2. What qualifies as a correct mask today: single-reviewer acceptance, consensus, adjudication, or a validated reference?
3. What image modalities, acquisition devices, institutions, and domain shifts must the first production pilot cover?
4. How many cases and reviewers flow through the system daily, and what are current median inspection time and full-redraw time?
5. Which annotation platform and mask formats/versioning conventions must the solution integrate with?
6. Where may images, masks, model outputs, and audit logs be processed and stored, and what retention/privacy requirements apply?
7. How should disagreements, second opinions, and adjudication be assigned while avoiding conflicts of interest or punitive reviewer scoring?
8. What evidence package—external validation, prospective silent run, human-factors testing, monitoring, or quality-system documentation—is required before operational use?
