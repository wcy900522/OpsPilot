const resourceIdFields = {
  cloud_resource: 'resource_id',
  k8s_cluster: 'k8s_cluster_id',
  k8s_deployment: 'k8s_deployment_id',
  k8s_service: 'k8s_service_id',
  k8s_ingress: 'k8s_ingress_id',
}

function resourceKey(node, index) {
  const data = node.data || {}
  const kind = node.node_type
  const id = data[resourceIdFields[kind]]
  if (id != null) return `resource:${kind}:${id}`
  if (kind === 'k8s_namespace' && data.k8s_cluster_id != null && data.namespace) {
    return `resource:${JSON.stringify([kind, data.k8s_cluster_id, data.namespace])}`
  }
  return `binding:${data.binding_source || kind}:${node.id}:${index}`
}

export function buildTopologyScene(topology, environmentId, matchesNode) {
  const groups = new Map()
  const edges = new Map()
  const environments = new Map()
  const nodes = topology.nodes || []
  const sourceEdges = topology.edges || []

  for (const node of nodes) {
    if (node.node_type === 'application') {
      groups.set(node.id, { id: node.id, layer: 0, source: node, bindings: [] })
    } else if (node.node_type === 'environment' && (!environmentId || String(node.data?.id) === String(environmentId))) {
      groups.set(node.id, { id: node.id, layer: 1, source: node, bindings: [] })
      if (node.data?.id != null) environments.set(String(node.data.id), node.id)
    }
  }

  function connect(source, target) {
    if (!groups.has(source) || !groups.has(target)) return
    const id = JSON.stringify([source, target])
    edges.set(id, { id, source, target })
  }

  for (const edge of sourceEdges) {
    if (edge.edge_type === 'contains') connect(edge.source, edge.target)
  }
  nodes.forEach((node, index) => {
    if (node.node_type === 'application' || node.node_type === 'environment') return
    const environment = environments.get(String(node.data?.environment_id))
    if ((environmentId || node.data?.environment_id != null) && !environment) return

    const id = resourceKey(node, index)
    if (!groups.has(id)) groups.set(id, { id, layer: 2, source: node, bindings: [] })
    groups.get(id).bindings.push(node)
    // Cloud and runtime bindings can have the same numeric ID. Each binding
    // carries its own environment, even if the API node IDs collide.
    if (environment) connect(environment, id)
  })

  const links = [...edges.values()]
  const parents = new Map()
  const children = new Map()
  for (const { source, target } of links) {
    if (!parents.has(target)) parents.set(target, [])
    if (!children.has(source)) children.set(source, [])
    parents.get(target).push(source)
    children.get(source).push(target)
  }
  const matching = [...groups.values()].filter(node =>
    (node.bindings.length ? node.bindings : [node.source]).some(matchesNode))
  const visible = new Set()
  const include = (ids) => ids.forEach(id => visible.add(id))
  for (const node of matching) {
    include(connectedNodes(node.id, parents))
    include(connectedNodes(node.id, children))
  }

  const environmentOrder = new Map([...environments.values()].map((id, index) => [id, index]))
  const environmentRank = node => Math.min(
    Infinity, ...(parents.get(node.id) || []).map(id => environmentOrder.get(id) ?? Infinity),
  )
  const visibleGroups = [...groups.values()].filter(node => visible.has(node.id))
  visibleGroups.sort((a, b) => a.layer - b.layer || (a.layer === 2 ? environmentRank(a) - environmentRank(b) : 0))
  return {
    nodes: visibleGroups,
    links: links.filter(edge => visible.has(edge.source) && visible.has(edge.target)),
    parents,
    children,
  }
}

export function connectedNodes(start, adjacency) {
  const visited = new Set([start])
  const remaining = [start]
  while (remaining.length) {
    for (const neighbor of adjacency.get(remaining.pop()) || []) {
      if (visited.has(neighbor)) continue
      visited.add(neighbor)
      remaining.push(neighbor)
    }
  }
  return visited
}

export function projectTopology(nodes, yaw, pitch, zoom) {
  const layerStep = 305
  const rowStep = 78
  const layers = [0, 1, 2].map(layer => nodes.filter(node => node.layer === layer))
  const longestLayer = Math.max(1, ...layers.map(layer => layer.length))
  const planeHeight = Math.max(105, (longestLayer - 1) * rowStep / 2 + 42)
  const cameraDistance = Math.max(1850, planeHeight * 3.5)
  const cYaw = Math.cos(yaw), sYaw = Math.sin(yaw)
  const cPitch = Math.cos(pitch), sPitch = Math.sin(pitch)

  function project(x, y, z) {
    const depth = z * cYaw - x * sYaw
    const scale = zoom * cameraDistance / (cameraDistance + depth * cPitch - y * sPitch)
    return {
      x: (x * cYaw + z * sYaw) * scale,
      y: (y * cPitch + depth * sPitch) * scale,
    }
  }

  const positions = layers.flatMap((layer, level) => layer.map((node, index) => ({
    ...node,
    ...project(0, (index - ((longestLayer > 8 ? longestLayer : layer.length) - 1) / 2) * rowStep, (level - 1) * layerStep),
  })))
  const planes = [0, 1, 2].map(level => {
    const z = (level - 1) * layerStep
    return {
      level,
      label: project(0, -planeHeight - 23, z),
      corners: [
        project(-87, -planeHeight, z), project(87, -planeHeight, z),
        project(87, planeHeight, z), project(-87, planeHeight, z),
      ],
    }
  })
  const points = [...positions, ...planes.flatMap(plane => [...plane.corners, plane.label])]
  const bounds = points.reduce((extent, point) => ({
    left: Math.min(extent.left, point.x),
    right: Math.max(extent.right, point.x),
    top: Math.min(extent.top, point.y),
    bottom: Math.max(extent.bottom, point.y),
  }), { left: 0, right: 0, top: 0, bottom: 0 })
  const width = Math.max(790, bounds.right - bounds.left + 220)
  const height = Math.max(350, bounds.bottom - bounds.top + 68)
  const offsetX = (width - bounds.left - bounds.right) / 2
  const offsetY = (height - bounds.top - bounds.bottom) / 2
  const translate = point => ({ ...point, x: point.x + offsetX, y: point.y + offsetY })

  return {
    width,
    height,
    nodes: positions.map(translate),
    planes: planes.map(plane => ({
      ...plane,
      label: translate(plane.label),
      points: plane.corners.map(translate).map(point => `${point.x},${point.y}`).join(' '),
    })),
  }
}
