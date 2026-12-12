def matches(query,stack):
    """Maintain no document tree; current ancestor stack determines paths."""
    steps=query.steps;memo={}
    def walk(si,di):
        key=si,di
        if key in memo:return memo[key]
        if di<0:return False
        step=steps[si];node=stack[di]
        if step.name!=('*','*') and step.name!=node.name:return False
        if step.attribute is not None and node.attributes.get(step.attribute)!=step.value:return False
        if si==0:answer=step.axis=='descendant' or di==0
        elif step.axis=='child':answer=walk(si-1,di-1)
        else:answer=any(walk(si-1,k) for k in range(di))
        memo[key]=answer;return answer
    return walk(len(steps)-1,len(stack)-1)
