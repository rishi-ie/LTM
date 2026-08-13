from .energy import optimize


def solve(field, query, maximum_layers=4096):
    return optimize(field, query, maximum_iterations=maximum_layers)
