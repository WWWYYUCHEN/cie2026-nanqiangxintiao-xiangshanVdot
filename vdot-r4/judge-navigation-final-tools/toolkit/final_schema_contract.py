from aonly_release_contract import A_CERT,independent_A_shape,require_A_certificate,require_owner_alignment
"""Read the actual independent latency certificate without rewriting its schema."""

def independent33_shape(review,owner_sha):
    schema=review.get('schema')
    if schema==A_CERT:return independent_A_shape(review)
    if schema=='r4-independent-stage33-all266-latency-certificate-v2':
        c=review['counters'];pointer=review['owner']
        if pointer['sha256']!=owner_sha:raise ValueError('independent33 exact original owner SHA differs')
        if c['required_IDs']!=266 or c['AB_targets']!=532 or c['required_RVV_candidates']!=519:
            raise ValueError('independent33 actual v2 scope differs')
        return dict(schema=schema,status=review['status'],owner_sha256=pointer['sha256'],
            numeric_IDs=c['numeric_IDs'],accepted=review['stage33_latency_accepted'],
            whole_Goal_accepted=review['whole_Goal_accepted'],identity_gaps=c['source_identity_gap_receipts'],
            independently_signed_latency_only=True,blocks=review['blocks'],errors=review['errors'],exit_code=review['exit_code'])
    if schema=='vdot-r4-timing-independent-review-v1':
        if review['owner_receipt']['sha256']!=owner_sha:raise ValueError('independent33 legacy exact owner SHA differs')
        if review['IDs']!=266 or set(review['roles'])!={'A','B'} or review['required_candidates']!=519:
            raise ValueError('independent33 legacy scope differs')
        return dict(schema=schema,status=review['status'],owner_sha256=owner_sha,accepted=review['status']=='PASS',legacy_contract=True)
    raise ValueError('independent33 schema unsupported: '+str(schema))

def require_independent33(review,owner_sha,require,*,aonly_alignment=None,review_sha=None):
    shape=independent33_shape(review,owner_sha)
    if shape['schema']==A_CERT:
        require_A_certificate(review,require)
        require_owner_alignment(aonly_alignment,owner_sha,review_sha,require)
        return shape
    if shape['schema']=='r4-independent-stage33-all266-latency-certificate-v2':
        c=review['counters']
        require(review['status']=='PASS_INDEPENDENT_ALL266_STAGE33_LATENCY' and review['stage33_latency_accepted'] is True
            and review['exit_code']==0 and not review['blocks'] and not review['errors']
            and c['numeric_IDs']==266 and c['boundary_only_IDs']==0 and c['source_identity_gap_receipts']==0
            and c['stage32_preserved_accepted'] is True and c['counter_preserved_accepted'] is True,
            'actual independent33 v2 is HOLD/FAIL or not full-scope; no promotion')
    else:
        require(review.get('status')=='PASS' and review.get('independent') is True and review.get('synthetic') is False,
                'independent33 legacy PASS/identity missing')
    return shape
