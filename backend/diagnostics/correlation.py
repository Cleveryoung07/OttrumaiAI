from collections import deque


def find_path(graph, start, destination):

    queue = deque([(start, [start])])
    visited = {start}

    while queue:

        current, path = queue.popleft()

        if current == destination:
            return path

        for neighbour in graph.get(current, []):

            if neighbour not in visited:
                visited.add(neighbour)

                queue.append(
                    (neighbour, path + [neighbour])
                )

    return None


def correlate_faults(faults, graph):

    correlations = []

    for i in range(len(faults)):

        for j in range(i + 1, len(faults)):

            first = faults[i]
            second = faults[j]

            first_layer = first["fault_layer"]
            second_layer = second["fault_layer"]

            path = find_path(
                graph,
                first_layer,
                second_layer
            )

            if path:

                correlations.append({
                    "upstream_fault": first_layer,
                    "downstream_fault": second_layer,
                    "relationship": "potential_dependency",
                    "path": path,
                    "explanation": (
                        f"{first_layer} is upstream of "
                        f"{second_layer} in the system graph."
                    )
                })

    return correlations