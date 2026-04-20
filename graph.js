function statusClass(status) {
  const classes = {
    eligible: "status-eligible",
    "conditionally eligible": "status-conditional",
    "adviser review": "status-review",
    "not eligible": "status-ineligible",
    "not eligible but close": "status-close",
    "foundation available": "status-foundation",
  };
  return classes[status] || "status-eligible";
}

function statusLabel(status) {
  const labels = {
    eligible: { cn: "符合要求", en: "Eligible" },
    "conditionally eligible": { cn: "有条件符合", en: "Conditionally eligible" },
    "adviser review": { cn: "建议人工审核", en: "Adviser review" },
    "not eligible": { cn: "当前不符合", en: "Not eligible" },
    "not eligible but close": { cn: "暂不符合但接近", en: "Not eligible but close" },
    "foundation available": { cn: "可走预科路径", en: "Foundation available" },
  };
  return labels[status] || labels.eligible;
}

export class GraphDataBuilder {
  build(rawGraph, comparisonDiffs = []) {
    const diffMap = new Map(comparisonDiffs.map((item) => [item.routeId, item]));
    const routeNodes = rawGraph.nodes.filter((node) => node.id !== "profile" && node.id !== "screening");
    const canUsePrimaryScope = routeNodes.some((node) => typeof node.primaryVisible === "boolean");
    const hasPrimaryRoutes = routeNodes.some((node) => node.primaryVisible);
    return {
      nodes: rawGraph.nodes.map((node) => ({
        ...node,
        subjectRelevant: this.isSubjectRelevant(node),
        scopeVisible: this.isScopeVisible(node, canUsePrimaryScope, hasPrimaryRoutes),
        comparison: diffMap.get(node.id) || null,
      })),
      edges: rawGraph.edges,
    };
  }

  isSubjectRelevant(node) {
    if (node.id === "profile" || node.id === "screening") {
      return true;
    }
    if (typeof node.relevant === "boolean") {
      return node.relevant;
    }
    const subjectChecks = Array.isArray(node.requirementChecks)
      ? node.requirementChecks.filter((check) => check.type === "subject")
      : [];
    if (!subjectChecks.length) {
      return true;
    }
    return subjectChecks.some((check) => check.passed || check.close || check.reviewRequired);
  }

  isScopeVisible(node, canUsePrimaryScope = false, hasPrimaryRoutes = false) {
    if (node.id === "profile" || node.id === "screening") {
      return true;
    }
    if (canUsePrimaryScope && hasPrimaryRoutes) {
      return Boolean(node.primaryVisible);
    }
    return this.isSubjectRelevant(node);
  }

  collectFilterValues(nodes) {
    const unique = (key) => [...new Set(nodes.map((node) => node[key]).filter(Boolean))];
    return {
      campuses: unique("campus"),
      faculties: unique("faculty"),
      modes: unique("studyMode"),
    };
  }
}

export class GraphRenderer {
  constructor(canvas, onSelect) {
    this.canvas = canvas;
    this.onSelect = onSelect;
    this.zoom = 1;
  }

  setZoom(percent) {
    this.zoom = percent / 100;
    this.canvas.style.transform = `scale(${this.zoom})`;
    this.canvas.style.transformOrigin = "top left";
  }

  render(graph, selectedNodeId, filters) {
    let visibleNodes = graph.nodes.filter((node) => this.matchesFilters(node, filters));
    const hasVisibleRoutes = visibleNodes.some((node) => node.routeType);
    if (filters.relevantOnly && !hasVisibleRoutes) {
      visibleNodes = graph.nodes.filter((node) =>
        this.matchesFilters(node, { ...filters, relevantOnly: false })
      );
    }

    this.canvas.innerHTML = "";
    const groups = [
      {
        titleCn: "输入与筛查",
        titleEn: "Input and Screening",
        nodes: visibleNodes.filter((node) => node.id === "profile" || node.id === "screening"),
      },
      {
        titleCn: "Year 1 路径",
        titleEn: "Year 1 Routes",
        nodes: visibleNodes.filter((node) => node.routeType === "Year 1"),
      },
      {
        titleCn: "Foundation 路径",
        titleEn: "Foundation Routes",
        nodes: visibleNodes.filter((node) => node.routeType === "Foundation"),
      },
      {
        titleCn: "Top-up / Transfer",
        titleEn: "Top-up / Transfer",
        nodes: visibleNodes.filter((node) => node.routeType === "Top-up" || node.routeType === "Transfer"),
      },
    ].filter((group) => group.nodes.length);

    const board = document.createElement("div");
    board.className = "graph-board";

    groups.forEach((group) => {
      const column = document.createElement("section");
      column.className = "graph-column";

      const header = document.createElement("div");
      header.className = "graph-column-header";
      header.innerHTML = `<h4>${group.titleCn}<span class="en-sub">${group.titleEn}</span></h4>`;
      column.appendChild(header);

      const list = document.createElement("div");
      list.className = "graph-column-list";

      group.nodes.forEach((node) => {
        const label = statusLabel(node.status);
        const button = document.createElement("button");
        button.type = "button";
        button.className = `graph-node ${statusClass(node.status)} ${selectedNodeId === node.id ? "active" : ""}`;
        button.dataset.nodeId = node.id;
        button.title = `${node.labelEn} | ${label.en}`;

        const diffBadge = node.comparison
          ? `<span class="comparison-badge ${node.comparison.trend.tone}">${node.comparison.trend.cn}<span class="en-sub">${node.comparison.trend.en}</span></span>`
          : "";

        button.innerHTML = `
          <span class="status-pill ${statusClass(node.status)}">${label.cn}<span class="en-sub">${label.en}</span></span>
          <strong>${node.labelCn}<span class="en-sub">${node.labelEn}</span></strong>
          <small>${node.shortCn}<span class="en-sub">${node.shortEn}</span></small>
          ${diffBadge}
        `;
        button.addEventListener("click", () => this.onSelect(node.id));
        button.addEventListener("mouseenter", () => button.classList.add("hovered"));
        button.addEventListener("mouseleave", () => button.classList.remove("hovered"));
        list.appendChild(button);
      });

      column.appendChild(list);
      board.appendChild(column);
    });

    this.canvas.appendChild(board);
  }

  matchesFilters(node, filters) {
    if (filters.relevantOnly && node.id !== "profile" && node.id !== "screening" && !node.scopeVisible) {
      return false;
    }
    if (filters.campus && node.campus !== filters.campus) {
      return false;
    }
    if (filters.faculty && node.faculty !== filters.faculty) {
      return false;
    }
    if (filters.studyMode && node.studyMode !== filters.studyMode) {
      return false;
    }
    return true;
  }
}

export class GraphInteractionController {
  constructor(renderer, builder, controls) {
    this.renderer = renderer;
    this.builder = builder;
    this.controls = controls;
    this.filters = { campus: "", faculty: "", studyMode: "", relevantOnly: true };
    this.selectedNodeId = null;
    this.graph = { nodes: [], edges: [] };
    this.comparisonDiffs = [];
    this.bindControls();
  }

  bindControls() {
    this.controls.campus.addEventListener("change", () => {
      this.filters.campus = this.controls.campus.value;
      this.redraw();
    });
    this.controls.faculty.addEventListener("change", () => {
      this.filters.faculty = this.controls.faculty.value;
      this.redraw();
    });
    this.controls.mode.addEventListener("change", () => {
      this.filters.studyMode = this.controls.mode.value;
      this.redraw();
    });
    if (this.controls.relevant) {
      this.controls.relevant.addEventListener("change", () => {
        this.filters.relevantOnly = this.controls.relevant.checked;
        this.populateFilterOptions();
        this.redraw();
      });
    }
    this.controls.zoom.addEventListener("input", () => {
      this.renderer.setZoom(Number(this.controls.zoom.value));
    });
  }

  setGraph(rawGraph, selectedNodeId, comparisonDiffs = []) {
    this.graph = this.builder.build(rawGraph, comparisonDiffs);
    this.selectedNodeId = selectedNodeId;
    this.comparisonDiffs = comparisonDiffs;
    this.populateFilterOptions();
    this.redraw();
  }

  setSelectedNode(nodeId) {
    this.selectedNodeId = nodeId;
    this.redraw();
  }

  applyComparison(diffs) {
    this.comparisonDiffs = diffs;
    this.graph = this.builder.build({ nodes: this.graph.nodes, edges: this.graph.edges }, diffs);
    this.redraw();
  }

  populateFilterOptions() {
    const filterSource = this.filters.relevantOnly
      ? this.graph.nodes.filter((node) => node.id === "profile" || node.id === "screening" || node.scopeVisible)
      : this.graph.nodes;
    const values = this.builder.collectFilterValues(filterSource);
    this.populateSelect(this.controls.campus, values.campuses);
    this.populateSelect(this.controls.faculty, values.faculties);
    this.populateSelect(this.controls.mode, values.modes);
  }

  populateSelect(select, values) {
    const current = select.value;
    select.innerHTML = `<option value="">全部 / All</option>${values.map((value) => `<option value="${value}">${value}</option>`).join("")}`;
    select.value = values.includes(current) ? current : "";
  }

  redraw() {
    this.renderer.render(this.graph, this.selectedNodeId, this.filters);
  }
}
