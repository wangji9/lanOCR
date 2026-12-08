<template>
  <div
    class="lz-card"
    :class="{
      'is-fullscreen': isFullscreen,
      'is-landscape-mobile': isFullscreen && isLandscapeView,
      'is-clean-hud': cleanHud,
    }"
  >
    <!-- Header Toolbar -->
    <div class="lz-header">
      <div class="lz-title-wrap">
        <span class="lz-badge-icon" aria-hidden="true">🏮</span>
        <div class="lz-title-block">
          <div class="lz-title-row">
            <strong class="lz-title">《聊斋志异》全球传播数字人文地图</strong>
            <span v-if="dataset?.is_custom" class="lz-source-pill custom">
              自定义数据表
            </span>
          </div>
        </div>
      </div>

      <div class="lz-actions">
        <button
          type="button"
          class="lz-btn lz-btn-mobile-filter"
          :class="{ active: mobileFiltersOpen }"
          @click="mobileFiltersOpen = !mobileFiltersOpen"
        >
          {{ mobileFiltersOpen ? '收起筛选' : '多维筛选与图层' }}
        </button>

        <button
          type="button"
          class="lz-btn"
          :class="{ active: uploadPanelOpen }"
          @click="uploadPanelOpen = !uploadPanelOpen"
        >
          上传表格更新
        </button>

        <div class="lz-basemap-group" role="group" aria-label="底图切换">
          <button
            v-for="bm in BASEMAP_OPTIONS"
            :key="bm.key"
            type="button"
            class="lz-seg-btn"
            :class="{ active: basemap === bm.key }"
            @click="setBasemap(bm.key)"
          >
            {{ bm.label }}
          </button>
        </div>

        <button type="button" class="lz-btn" @click="fitVisibleBounds">适配全图</button>
        <button type="button" class="lz-btn" @click="toggleLandscapeFullscreen">
          {{ isFullscreen && isLandscapeView ? '退出横屏' : '横屏全览' }}
        </button>
        <button type="button" class="lz-btn" @click="toggleFullscreen">
          {{ isFullscreen ? '退出全屏' : '全屏' }}
        </button>
      </div>
    </div>

    <!-- Spreadsheet Upload & Reset Bar -->
    <div v-if="uploadPanelOpen" class="lz-upload-bar">
      <div class="lz-upload-left">
        <span class="lz-upload-hint">
          支持上传 `.xlsx`（可含「中文母本 / 外文翻译本 / 外文改编本 / 中文回译本」多工作表或单表）或 `.csv` 更新地图数据。
          当前数据源：<strong>{{ dataset?.source_filename }}</strong>（{{ dataset?.summary.total_records || 0 }} 条记录）
        </span>
      </div>
      <div class="lz-upload-controls">
        <label class="lz-radio-pill">
          <input v-model="uploadMode" type="radio" value="replace" />
          <span>覆盖替换</span>
        </label>
        <label class="lz-radio-pill">
          <input v-model="uploadMode" type="radio" value="append" />
          <span>追加合并</span>
        </label>
        <label class="lz-btn lz-btn-primary lz-file-label" :class="{ disabled: uploading }">
          <input
            ref="fileInputRef"
            type="file"
            accept=".xlsx,.csv"
            class="lz-file-hidden"
            :disabled="uploading"
            @change="onFilePicked"
          />
          {{ uploading ? '解析入库中...' : '选择表格并更新地图' }}
        </label>
        <button
          v-if="dataset?.is_custom"
          type="button"
          class="lz-btn"
          :disabled="uploading"
          @click="handleResetDataset"
        >
          恢复内置数据
        </button>
      </div>
      <div v-if="uploadStatusMsg" class="lz-upload-status" :class="{ isErr: uploadStatusIsError }">
        {{ uploadStatusMsg }}
      </div>
    </div>

    <!-- Primary Controls Strip: Layer + Scale + Symbol + KPIs -->
    <div class="lz-controls-strip" :class="{ 'mobile-collapsed': !mobileFiltersOpen }">
      <div class="lz-control-row">
        <!-- Layer Switch -->
        <div class="lz-ctrl-block">
          <span class="lz-ctrl-label">展示图层</span>
          <div class="lz-seg-pill">
            <button
              type="button"
              class="lz-seg-item"
              :class="{ active: layer === 'publications' }"
              @click="layer = 'publications'"
            >
              出版物—出版地
            </button>
            <button
              type="button"
              class="lz-seg-item"
              :class="{ active: layer === 'stories' }"
              @click="layer = 'stories'"
            >
              子故事—出版地
            </button>
          </div>
        </div>

        <!-- Scale Switch -->
        <div class="lz-ctrl-block">
          <span class="lz-ctrl-label">空间尺度</span>
          <div class="lz-seg-pill">
            <button
              type="button"
              class="lz-seg-item"
              :class="{ active: scaleMode === 'auto' }"
              @click="scaleMode = 'auto'"
            >
              自动聚分
            </button>
            <button
              type="button"
              class="lz-seg-item"
              :class="{ active: scaleMode === 'country' }"
              @click="scaleMode = 'country'"
            >
              国家尺度
            </button>
            <button
              type="button"
              class="lz-seg-item"
              :class="{ active: scaleMode === 'city' }"
              @click="scaleMode = 'city'"
            >
              城市尺度
            </button>
          </div>
        </div>

        <!-- Symbol Mode -->
        <div class="lz-ctrl-block">
          <span class="lz-ctrl-label">符号样式</span>
          <div class="lz-seg-pill">
            <button
              type="button"
              class="lz-seg-item"
              :class="{ active: symbolMode === 'pie' }"
              @click="symbolMode = 'pie'"
            >
              学术比例饼点
            </button>
            <button
              type="button"
              class="lz-seg-item"
              :class="{ active: symbolMode === 'halo' }"
              @click="symbolMode = 'halo'"
            >
              光晕热力点
            </button>
            <button
              type="button"
              class="lz-seg-item"
              :class="{ active: symbolMode === 'badge' }"
              @click="symbolMode = 'badge'"
            >
              分级微牌
            </button>
          </div>
        </div>

        <!-- Diffusion Path Mode -->
        <div class="lz-ctrl-block">
          <span class="lz-ctrl-label">传播路径</span>
          <div class="lz-seg-pill">
            <button
              type="button"
              class="lz-seg-item"
              :class="{ active: routeMode === 'all' }"
              @click="routeMode = 'all'"
            >
              源流扩散网络
            </button>
            <button
              type="button"
              class="lz-seg-item"
              :class="{ active: routeMode === 'chronological' }"
              @click="routeMode = 'chronological'"
            >
              历时重心迁徙
            </button>
            <button
              type="button"
              class="lz-seg-item"
              :class="{ active: routeMode === 'off' }"
              @click="routeMode = 'off'"
            >
              隐藏路径
            </button>
          </div>
        </div>

        <!-- Live KPI Badges -->
        <div class="lz-kpi-strip">
          <span class="lz-kpi"><strong>{{ markerClusters.length }}</strong> 个{{ effectiveScale === 'country' ? '国家' : '城市' }}节点</span>
          <span class="lz-kpi"><strong>{{ totalMetricCount }}</strong> {{ layer === 'publications' ? '种出版物' : '篇次子故事' }}</span>
          <span v-if="routeMode !== 'off'" class="lz-kpi"><strong>{{ diffusionRoutes.length }}</strong> 条传播路径</span>
          <span class="lz-kpi"><strong>{{ matchedRawRecords.length }}</strong> 条明细记录</span>
        </div>
      </div>

      <!-- Sub-story retrieval bar when in Story Layer -->
      <div v-if="layer === 'stories'" class="lz-story-search-row">
        <span class="lz-ctrl-label">子故事检索</span>
        <input
          v-model="storyQuery"
          type="text"
          class="lz-input lz-story-input"
          placeholder="搜索子故事中文篇名或外文题名（如：画皮、劳山道士、婴宁、Họa bì...）"
        />
        <select v-model="selectedStory" class="lz-select lz-story-select">
          <option value="">全部子故事（{{ storyOptionStats.length }} 种）</option>
          <option v-for="st in storyOptionStats.slice(0, 150)" :key="st.name" :value="st.name">
            {{ st.name }}（{{ st.count }} 出版次）
          </option>
        </select>
        <div class="lz-hot-stories">
          <button
            v-for="hot in topHotStories"
            :key="hot.name"
            type="button"
            class="lz-hot-chip"
            :class="{ active: selectedStory === hot.name }"
            @click="selectedStory = selectedStory === hot.name ? '' : hot.name"
          >
            {{ hot.name }} ({{ hot.count }})
          </button>
        </div>
      </div>

      <!-- 6-Dimension Cross Filter Matrix -->
      <div class="lz-filter-matrix">
        <!-- Doc Type Pills -->
        <div class="lz-doc-types-bar">
          <span class="lz-ctrl-label">文献类型</span>
          <div class="lz-doc-pills">
            <button
              v-for="dt in DOC_TYPE_CONFIG"
              :key="dt.key"
              type="button"
              class="lz-type-chip"
              :class="{ active: activeDocTypes.includes(dt.key) }"
              :style="{
                '--chip-color': dt.color,
                '--chip-bg': dt.tint,
              }"
              @click="toggleDocType(dt.key)"
            >
              <span class="lz-dot" :style="{ background: dt.color }" />
              <span>{{ dt.label }}</span>
              <span class="lz-cnt">({{ docTypeCounts[dt.key] || 0 }})</span>
            </button>
          </div>
        </div>

        <!-- 5 Dropdown / Search Cross Filters -->
        <div class="lz-select-grid">
          <label class="lz-field">
            <span>语种</span>
            <select v-model="filterLanguage" class="lz-select">
              <option value="">全部语种</option>
              <option v-for="opt in languageOptions" :key="opt.name" :value="opt.name">
                {{ opt.name }} ({{ opt.count }})
              </option>
            </select>
          </label>

          <label class="lz-field">
            <span>译者国籍</span>
            <select v-model="filterNationality" class="lz-select">
              <option value="">全部国籍</option>
              <option v-for="opt in nationalityOptions" :key="opt.name" :value="opt.name">
                {{ opt.name }} ({{ opt.count }})
              </option>
            </select>
          </label>

          <label class="lz-field">
            <span>作品体裁</span>
            <select v-model="filterGenre" class="lz-select">
              <option value="">全部体裁</option>
              <option v-for="opt in genreOptions" :key="opt.name" :value="opt.name">
                {{ opt.name }} ({{ opt.count }})
              </option>
            </select>
          </label>

          <label class="lz-field">
            <span>文献载体</span>
            <select v-model="filterCarrier" class="lz-select">
              <option value="">全部载体</option>
              <option v-for="opt in carrierOptions" :key="opt.name" :value="opt.name">
                {{ opt.name }} ({{ opt.count }})
              </option>
            </select>
          </label>

          <label class="lz-field lz-field-wide">
            <span>译者 / 作者</span>
            <input
              v-model="filterTranslator"
              type="text"
              list="lz-translator-datalist"
              class="lz-input"
              placeholder="输入或选择译者/作者（如 Giles, 柴田天马）"
            />
            <datalist id="lz-translator-datalist">
              <option v-for="opt in translatorOptions.slice(0, 120)" :key="opt.name" :value="opt.name">
                {{ opt.name }} ({{ opt.count }})
              </option>
            </datalist>
          </label>

          <div class="lz-filter-reset-wrap">
            <button v-if="hasActiveFilters" type="button" class="lz-btn" @click="resetAllFilters">
              清空筛选
            </button>
          </div>
        </div>
      </div>
    </div>

    <!-- Main Interactive Workspace: Map + Side Bibliographic / Route Inspector -->
    <div class="lz-main-stage" :class="{ 'has-inspector': !!(selectedCluster || selectedRoute) }">
      <div class="lz-map-pane">
        <div v-if="tileWarning" class="lz-tile-warn">
          {{ tileWarning }}
          <button type="button" class="lz-warn-close" @click="tileWarning = ''">×</button>
        </div>

        <div ref="mapElRef" class="lz-map-canvas" />

        <div v-if="loading" class="lz-loading-overlay">正在加载《聊斋志异》全球传播数据...</div>
      </div>

      <!-- Selected Route Inspector -->
      <aside v-if="selectedRoute && !selectedCluster" class="lz-inspector">
        <div class="lz-ins-head">
          <div>
            <div class="lz-ins-title">
              {{ selectedRoute.fromLabel }} ➔ {{ selectedRoute.toLabel }}
              <span class="lz-ins-count">{{ selectedRoute.count }} 项依据</span>
            </div>
            <div class="lz-ins-sub">
              <span class="lz-route-type-badge" :style="{ background: selectedRoute.tint, color: selectedRoute.color }">
                {{ selectedRoute.kindLabel }}
              </span>
              <span v-if="selectedRoute.yearSpan">{{ selectedRoute.yearSpan }}</span>
            </div>
          </div>
          <button type="button" class="lz-ins-close" @click="selectedRouteKey = ''">✕</button>
        </div>

        <div class="lz-ins-search">
          <div class="lz-route-scholarly-note">{{ selectedRoute.rationale }}</div>
          <button type="button" class="lz-btn lz-btn-ai" @click="askAgentAboutRoute">
            ✦ 智能体研判此传播路径
          </button>
        </div>

        <div class="lz-ins-list">
          <div v-for="rec in selectedRoute.records.slice(0, 60)" :key="rec.id" class="lz-bib-card">
            <div class="lz-bib-top">
              <span class="lz-bib-type" :style="{ background: docTypeTint(rec.doc_type), color: docTypeColor(rec.doc_type) }">
                {{ rec.doc_type_label }}
              </span>
              <span v-if="rec.year" class="lz-bib-year">{{ rec.year }} 年</span>
              <span class="lz-bib-badge">{{ rec.language }}</span>
              <span v-if="rec.genre_raw" class="lz-bib-badge genre">{{ rec.genre_raw }}</span>
            </div>
            <div class="lz-bib-work">{{ rec.work_title }}</div>
            <div class="lz-bib-meta">
              <span><strong>子故事：</strong>{{ rec.raw_story }}</span>
              <span><strong>译者/作者：</strong>{{ rec.translator }}</span>
              <span><strong>出版地：</strong>{{ rec.raw_country }} · {{ rec.raw_city }}</span>
              <span v-if="rec.has_reference !== '未注明'"><strong>参照本线索：</strong>{{ rec.has_reference }}</span>
            </div>
          </div>
        </div>
      </aside>

      <!-- Node Click Bibliographic Detail Drawer -->
      <aside v-else-if="selectedCluster" class="lz-inspector">
        <div class="lz-ins-head">
          <div>
            <div class="lz-ins-title">
              {{ selectedCluster.label }}
              <span class="lz-ins-count">共 {{ selectedCluster.total }} {{ layer === 'publications' ? '种出版物' : '条收录记录' }}</span>
            </div>
            <div class="lz-ins-sub">
              {{ selectedCluster.scale === 'country' ? '国家尺度聚合节点 · 可放大地图至 Lv.4+ 或切至「城市尺度」分解城市' : `所属国家：${selectedCluster.country}` }}
            </div>
          </div>
          <button type="button" class="lz-ins-close" @click="selectedClusterKey = ''">✕</button>
        </div>

        <!-- Proportion Bar for the clicked node -->
        <div class="lz-ins-dist">
          <div class="lz-dist-bar">
            <span
              v-for="dt in DOC_TYPE_CONFIG"
              :key="dt.key"
              v-show="(selectedCluster.byType[dt.key] || 0) > 0"
              class="lz-dist-seg"
              :style="{
                width: `${((selectedCluster.byType[dt.key] || 0) / Math.max(1, selectedCluster.total)) * 100}%`,
                background: dt.color,
              }"
              :title="`${dt.label}: ${selectedCluster.byType[dt.key] || 0}`"
            />
          </div>
          <div class="lz-dist-labels">
            <span
              v-for="dt in DOC_TYPE_CONFIG"
              :key="dt.key"
              v-show="(selectedCluster.byType[dt.key] || 0) > 0"
              class="lz-dist-lbl"
            >
              <i :style="{ background: dt.color }" />
              {{ dt.label }} {{ selectedCluster.byType[dt.key] }}
            </span>
          </div>
        </div>

        <!-- Bibliographic Search inside node + Connected Routes -->
        <div class="lz-ins-search">
          <div v-if="selectedClusterRoutes.length" class="lz-connected-routes">
            <span class="lz-cr-label">关联传播路径（点击溯源）：</span>
            <div class="lz-cr-pills">
              <button
                v-for="rt in selectedClusterRoutes"
                :key="rt.key"
                type="button"
                class="lz-cr-pill"
                @click="focusRoute(rt.key)"
              >
                <i :style="{ background: rt.color }" />
                {{ rt.fromLabel }} → {{ rt.toLabel }} ({{ rt.count }})
              </button>
            </div>
          </div>
          <input
            v-model="inspectorSearch"
            type="text"
            class="lz-input"
            placeholder="在当前节点内筛选书名、译者、子故事或出版社..."
          />
          <button type="button" class="lz-btn lz-btn-ai" @click="askAgentAboutNode">
            ✦ 智能体研判此地传播史
          </button>
        </div>

        <!-- Literature Cards List -->
        <div class="lz-ins-list">
          <template v-if="layer === 'publications'">
            <div
              v-for="pub in filteredInspectorPublications"
              :key="pub.pubId"
              class="lz-bib-card"
            >
              <div class="lz-bib-top">
                <span class="lz-bib-type" :style="{ background: docTypeTint(pub.rep.doc_type), color: docTypeColor(pub.rep.doc_type) }">
                  {{ pub.rep.doc_type_label }}
                </span>
                <span v-if="pub.rep.year" class="lz-bib-year">{{ pub.rep.year }} 年</span>
                <span class="lz-bib-badge">{{ pub.rep.language }}</span>
                <span class="lz-bib-badge">{{ pub.rep.carrier }}</span>
                <span v-if="pub.rep.genre_raw" class="lz-bib-badge genre">{{ pub.rep.genre_raw }}</span>
              </div>
              <div class="lz-bib-work">{{ pub.rep.work_title }}</div>
              <div class="lz-bib-meta">
                <span><strong>译者/作者：</strong>{{ pub.rep.translator }}</span>
                <span v-if="pub.rep.translator_nationality.length">
                  <strong>国籍：</strong>{{ pub.rep.translator_nationality.join('、') }}
                </span>
                <span><strong>出版地：</strong>{{ pub.rep.raw_country }} · {{ pub.rep.raw_city }}</span>
                <span v-if="pub.rep.publisher !== '未注明'"><strong>出版社：</strong>{{ pub.rep.publisher }}</span>
                <span v-if="pub.rep.edition !== '未注明'"><strong>版本：</strong>{{ pub.rep.edition }}</span>
                <span v-if="pub.rep.has_reference !== '未注明'"><strong>参照本：</strong>{{ pub.rep.has_reference }}</span>
              </div>
              <div class="lz-bib-stories-foot">
                <button
                  type="button"
                  class="lz-stories-toggle"
                  @click="togglePubExpand(pub.pubId)"
                >
                  {{ expandedPubIds[pub.pubId] ? '收起收录篇目' : `查看收录子故事（${pub.stories.length} 篇）` }}
                </button>
                <div v-if="expandedPubIds[pub.pubId]" class="lz-pub-story-list">
                  <div v-for="st in pub.stories" :key="st.id" class="lz-pub-story-item">
                    <span class="lz-st-raw">{{ st.raw_story }}</span>
                    <span v-if="st.story_canonical && st.story_canonical !== st.raw_story" class="lz-st-canon">
                      [{{ st.story_canonical }}]
                    </span>
                  </div>
                </div>
              </div>
            </div>
          </template>

          <template v-else>
            <div
              v-for="rec in filteredInspectorStories"
              :key="rec.id"
              class="lz-bib-card"
            >
              <div class="lz-bib-top">
                <span class="lz-bib-type" :style="{ background: docTypeTint(rec.doc_type), color: docTypeColor(rec.doc_type) }">
                  {{ rec.doc_type_label }}
                </span>
                <span v-if="rec.year" class="lz-bib-year">{{ rec.year }} 年</span>
                <span class="lz-bib-badge">{{ rec.language }}</span>
                <span class="lz-bib-badge">{{ rec.carrier }}</span>
              </div>
              <div class="lz-bib-story-title">
                <strong>{{ rec.raw_story }}</strong>
                <span v-if="rec.story_canonical && rec.story_canonical !== rec.raw_story" class="lz-canon-tag">
                  规范篇目：{{ rec.story_canonical }}
                </span>
              </div>
              <div class="lz-bib-meta">
                <span><strong>所载图书/期刊：</strong>{{ rec.work_title }}</span>
                <span><strong>译者/作者：</strong>{{ rec.translator }}</span>
                <span><strong>出版地：</strong>{{ rec.raw_country }} · {{ rec.raw_city }}</span>
                <span v-if="rec.publisher !== '未注明'"><strong>出版社：</strong>{{ rec.publisher }}</span>
                <span v-if="rec.edition !== '未注明'"><strong>版本：</strong>{{ rec.edition }}</span>
                <span v-if="rec.genre_raw"><strong>体裁：</strong>{{ rec.genre_raw }}</span>
                <span v-if="rec.has_reference !== '未注明'"><strong>参照本：</strong>{{ rec.has_reference }}</span>
              </div>
            </div>
          </template>
        </div>
      </aside>
    </div>

    <!-- Horizontal Timeline + Linked ECharts Annual Curve -->
    <div class="lz-temporal-deck">
      <div class="lz-timeline-bar">
        <div class="lz-tl-modes">
          <div class="lz-seg-pill">
            <button
              type="button"
              class="lz-seg-item"
              :class="{ active: temporalMode === 'cumulative' }"
              @click="temporalMode = 'cumulative'"
            >
              累计性传播
            </button>
            <button
              type="button"
              class="lz-seg-item"
              :class="{ active: temporalMode === 'interval' }"
              @click="temporalMode = 'interval'"
            >
              阶段性传播
            </button>
          </div>

          <label class="lz-undated-chk">
            <input v-model="includeUndated" type="checkbox" />
            <span>含无明确纪年母本/文献</span>
          </label>

          <div class="lz-seg-pill lz-analytics-switch" title="切换右侧规律发现图视角">
            <button
              type="button"
              class="lz-seg-item"
              :class="{ active: patternChartMode === 'decade_lang' }"
              @click="patternChartMode = 'decade_lang'"
            >
              语种传播波次矩阵
            </button>
            <button
              type="button"
              class="lz-seg-item"
              :class="{ active: patternChartMode === 'story_lang' }"
              @click="patternChartMode = 'story_lang'"
            >
              篇目×语种接受热力
            </button>
          </div>
        </div>

        <div class="lz-tl-playback">
          <button
            type="button"
            class="lz-btn lz-btn-primary"
            @click="togglePlay"
          >
            {{ isPlaying ? '暂停演化' : '▶ 动态播放' }}
          </button>
          <button type="button" class="lz-btn" @click="resetTimeline">重置全时段</button>
        </div>

        <div class="lz-tl-inputs">
          <label class="lz-yr-box">
            <span>起始年</span>
            <input
              v-model.number="timelineStart"
              type="number"
              :min="dataMinYear"
              :max="timelineEnd"
              :disabled="temporalMode === 'cumulative'"
            />
          </label>
          <span class="lz-yr-sep">—</span>
          <label class="lz-yr-box">
            <span>截止年</span>
            <input
              v-model.number="timelineEnd"
              type="number"
              :min="temporalMode === 'interval' ? timelineStart : dataMinYear"
              :max="dataMaxYear"
            />
          </label>
        </div>
      </div>

      <!-- Sliders -->
      <div class="lz-slider-row">
        <span class="lz-slider-edge">{{ dataMinYear }}</span>
        <div class="lz-sliders-wrap">
          <input
            v-if="temporalMode === 'interval'"
            v-model.number="timelineStart"
            type="range"
            :min="dataMinYear"
            :max="timelineEnd"
            class="lz-range"
            aria-label="起始年份滑块"
          />
          <input
            v-model.number="timelineEnd"
            type="range"
            :min="temporalMode === 'interval' ? timelineStart : dataMinYear"
            :max="dataMaxYear"
            class="lz-range lz-range-end"
            aria-label="截止年份滑块"
          />
        </div>
        <span class="lz-slider-edge">{{ dataMaxYear }}</span>
      </div>

      <!-- Dual Linked ECharts Analytics Deck -->
      <div class="lz-charts-grid">
        <div class="lz-chart-wrap">
          <div class="lz-chart-head">
            <span class="lz-chart-title">
              年度{{ layer === 'publications' ? '独立出版物' : '子故事收录' }}数量历时变化折线图（点击年份跳转）
            </span>
            <span class="lz-chart-window">
              {{ temporalMode === 'cumulative' ? `截至 ${timelineEnd} 年` : `${timelineStart} — ${timelineEnd} 年` }}
            </span>
          </div>
          <div ref="chartElRef" class="lz-chart-canvas" />
        </div>

        <div class="lz-chart-wrap">
          <div class="lz-chart-head">
            <span class="lz-chart-title">
              {{
                patternChartMode === 'decade_lang'
                  ? '年代波次 × 语种传播重心迁徙矩阵（点击气泡聚焦时空与语种）'
                  : '经典篇目 × 语种跨文化接受偏好矩阵（点击格点追踪单篇路径）'
              }}
            </span>
            <span v-if="patternDiscoveryInsight" class="lz-chart-insight">{{ patternDiscoveryInsight }}</span>
          </div>
          <div ref="patternChartElRef" class="lz-chart-canvas" />
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import * as echarts from 'echarts/core'
import { HeatmapChart, LineChart, ScatterChart } from 'echarts/charts'
import {
  GridComponent,
  LegendComponent,
  MarkAreaComponent,
  MarkLineComponent,
  TooltipComponent,
  VisualMapComponent,
} from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'
import type { LiaozhaiDocType, LiaozhaiMapDataset, LiaozhaiMapRecord } from '@/types/ocr'
import { BASEMAP_OPTIONS, buildBasemapLayers, projectToBasemap, type BasemapKind } from '@/utils/leafletBasemaps'

echarts.use([
  LineChart,
  ScatterChart,
  HeatmapChart,
  GridComponent,
  TooltipComponent,
  LegendComponent,
  VisualMapComponent,
  MarkAreaComponent,
  MarkLineComponent,
  CanvasRenderer,
])

type LayerMode = 'publications' | 'stories'
type ScaleMode = 'auto' | 'country' | 'city'
type SymbolMode = 'pie' | 'halo' | 'badge'
type RouteMode = 'all' | 'chronological' | 'off'
type TemporalMode = 'cumulative' | 'interval'
type PatternChartMode = 'decade_lang' | 'story_lang'

interface DiffusionRoute {
  key: string
  fromKey: string
  toKey: string
  fromLabel: string
  toLabel: string
  fromLat: number
  fromLng: number
  toLat: number
  toLng: number
  kind: 'source_translation' | 'adaptation' | 'retranslation' | 'chronological' | 'domestic_relay'
  kindLabel: string
  color: string
  tint: string
  count: number
  firstYear: number | null
  lastYear: number | null
  yearSpan: string
  badgeText: string
  rationale: string
  records: LiaozhaiMapRecord[]
  curveSign: number
}

interface ClusterPubGroup {
  pubId: string
  rep: LiaozhaiMapRecord
  stories: LiaozhaiMapRecord[]
}

interface MarkerCluster {
  key: string
  scale: 'country' | 'city'
  label: string
  country: string
  lat: number
  lng: number
  total: number
  byType: Record<LiaozhaiDocType, number>
  records: LiaozhaiMapRecord[]
  publications: ClusterPubGroup[]
}

const DOC_TYPE_CONFIG: Array<{ key: LiaozhaiDocType; label: string; color: string; tint: string }> = [
  { key: 'chinese_original', label: '中文母本', color: '#dc2626', tint: '#fee2e2' },
  { key: 'foreign_translation', label: '外文翻译本', color: '#2563eb', tint: '#dbeafe' },
  { key: 'foreign_adaptation', label: '外文改编本', color: '#d97706', tint: '#fef3c7' },
  { key: 'chinese_retranslation', label: '中文回译本', color: '#059669', tint: '#d1fae5' },
]

const DOC_TYPE_MAP = Object.fromEntries(DOC_TYPE_CONFIG.map((d) => [d.key, d])) as Record<
  LiaozhaiDocType,
  { key: LiaozhaiDocType; label: string; color: string; tint: string }
>

const props = withDefaults(
  defineProps<{
    dataset: LiaozhaiMapDataset | null
    loading?: boolean
    uploading?: boolean
    uploadAction?: (file: File, mode: 'replace' | 'append') => Promise<boolean>
  }>(),
  { loading: false, uploading: false }
)

const emit = defineEmits<{
  (e: 'upload', file: File, mode: 'replace' | 'append'): void
  (e: 'reset'): void
  (e: 'ask-agent', prompt: string): void
}>()

// Map & UI chrome state
const mapElRef = ref<HTMLElement | null>(null)
const chartElRef = ref<HTMLElement | null>(null)
const patternChartElRef = ref<HTMLElement | null>(null)
const fileInputRef = ref<HTMLInputElement | null>(null)

const basemap = ref<BasemapKind>('osm')
const isFullscreen = ref(false)
const isLandscapeView = ref(false)
const cleanHud = ref(false)
const mobileFiltersOpen = ref(false)
const uploadPanelOpen = ref(false)
const uploadMode = ref<'replace' | 'append'>('replace')
const uploadStatusMsg = ref('')
const uploadStatusIsError = ref(false)
const tileWarning = ref('')
const mapZoom = ref(2)

// Core Domain Controls
const layer = ref<LayerMode>('publications')
const scaleMode = ref<ScaleMode>('auto')
const symbolMode = ref<SymbolMode>('pie')
const routeMode = ref<RouteMode>('all')
const temporalMode = ref<TemporalMode>('cumulative')
const patternChartMode = ref<PatternChartMode>('decade_lang')
const includeUndated = ref(true)

// Temporal Range
const dataMinYear = computed(() => props.dataset?.summary?.min_year || 1835)
const dataMaxYear = computed(() => props.dataset?.summary?.max_year || 2022)
const timelineStart = ref(1835)
const timelineEnd = ref(2022)
const isPlaying = ref(false)
let playTimer: number | null = null

// Sub-story & 6-Dimension Filters
const storyQuery = ref('')
const selectedStory = ref('')
const activeDocTypes = ref<LiaozhaiDocType[]>([
  'chinese_original',
  'foreign_translation',
  'foreign_adaptation',
  'chinese_retranslation',
])
const filterLanguage = ref('')
const filterTranslator = ref('')
const filterNationality = ref('')
const filterGenre = ref('')
const filterCarrier = ref('')

// Inspector State
const selectedClusterKey = ref('')
const selectedRouteKey = ref('')
const hoveredRouteKey = ref('')
const inspectorSearch = ref('')
const expandedPubIds = ref<Record<string, boolean>>({})

let mapInstance: L.Map | null = null
let tileLayers: L.Layer[] = []
let routeGroup: L.LayerGroup | null = null
let overlayGroup: L.LayerGroup | null = null
let resizeObs: ResizeObserver | null = null
let chartInstance: echarts.ECharts | null = null
let patternChartInstance: echarts.ECharts | null = null
let tileErrCount = 0

watch(
  () => [dataMinYear.value, dataMaxYear.value] as const,
  ([mn, mx]) => {
    timelineStart.value = mn
    timelineEnd.value = mx
  },
  { immediate: true }
)

watch(timelineStart, (val) => {
  if (val > timelineEnd.value) timelineEnd.value = val
})
watch(timelineEnd, (val) => {
  if (val < timelineStart.value && temporalMode.value === 'interval') {
    timelineStart.value = val
  }
})

const effectiveScale = computed<'country' | 'city'>(() => {
  if (scaleMode.value === 'country') return 'country'
  if (scaleMode.value === 'city') return 'city'
  return mapZoom.value >= 4 ? 'city' : 'country'
})

const effectiveScaleLabel = computed(() => {
  if (scaleMode.value === 'auto') {
    return effectiveScale.value === 'country' ? '自动聚分（当前：国家）' : '自动聚分（当前：城市）'
  }
  return scaleMode.value === 'country' ? '国家尺度' : '城市尺度'
})

const allRecords = computed(() => props.dataset?.records || [])

function countOptionField(getter: (r: LiaozhaiMapRecord) => string[]): Array<{ name: string; count: number }> {
  const m = new Map<string, number>()
  for (const r of allRecords.value) {
    for (const v of getter(r)) {
      if (!v || v === '未注明') continue
      m.set(v, (m.get(v) || 0) + 1)
    }
  }
  return [...m.entries()]
    .map(([name, count]) => ({ name, count }))
    .sort((a, b) => b.count - a.count)
}

const languageOptions = computed(() => countOptionField((r) => (r.language ? [r.language] : [])))
const nationalityOptions = computed(() => countOptionField((r) => r.translator_nationality || []))
const genreOptions = computed(() =>
  countOptionField((r) => (r.genre_raw ? [r.genre_raw] : r.genre ? [r.genre] : []))
)
const carrierOptions = computed(() => countOptionField((r) => (r.carrier ? [r.carrier] : [])))
const translatorOptions = computed(() => countOptionField((r) => r.translator_list || []))

// Records matching 6D cross-filters + story query (BEFORE temporal window, used for ECharts timeline curve)
const dimensionFilteredRecords = computed(() => {
  const docSet = new Set(activeDocTypes.value)
  const trQ = filterTranslator.value.trim().toLowerCase()
  const stQ = storyQuery.value.trim().toLowerCase()
  const selSt = selectedStory.value

  return allRecords.value.filter((r) => {
    if (!docSet.has(r.doc_type)) return false
    if (filterLanguage.value && r.language !== filterLanguage.value) return false
    if (filterNationality.value && !(r.translator_nationality || []).includes(filterNationality.value)) return false
    if (filterGenre.value && (r.genre_raw || r.genre) !== filterGenre.value) return false
    if (filterCarrier.value && r.carrier !== filterCarrier.value) return false
    if (trQ) {
      const hit =
        r.translator.toLowerCase().includes(trQ) ||
        (r.translator_list || []).some((t) => t.toLowerCase().includes(trQ))
      if (!hit) return false
    }
    if (layer.value === 'stories') {
      if (selSt && r.story_canonical !== selSt) return false
      if (stQ) {
        const hitSt =
          r.raw_story.toLowerCase().includes(stQ) ||
          r.story_canonical.toLowerCase().includes(stQ) ||
          r.work_title.toLowerCase().includes(stQ)
        if (!hitSt) return false
      }
    }
    return true
  })
})

const storyOptionStats = computed(() => {
  const m = new Map<string, Set<string>>()
  for (const r of allRecords.value) {
    if (!r.story_canonical) continue
    if (!m.has(r.story_canonical)) m.set(r.story_canonical, new Set())
    m.get(r.story_canonical)!.add(r.pub_id)
  }
  return [...m.entries()]
    .map(([name, pubs]) => ({ name, count: pubs.size }))
    .sort((a, b) => b.count - a.count)
})

const topHotStories = computed(() => {
  return storyOptionStats.value
    .filter((s) => !s.name.includes('全本/总述') && !s.name.includes('选本'))
    .slice(0, 8)
})

const docTypeCounts = computed(() => {
  const counts: Record<LiaozhaiDocType, number> = {
    chinese_original: 0,
    foreign_translation: 0,
    foreign_adaptation: 0,
    chinese_retranslation: 0,
  }
  for (const r of matchedRawRecords.value) {
    counts[r.doc_type] = (counts[r.doc_type] || 0) + 1
  }
  return counts
})

// Apply temporal window on top of dimensionFilteredRecords
const matchedRawRecords = computed(() => {
  const s = timelineStart.value
  const e = timelineEnd.value
  return dimensionFilteredRecords.value.filter((r) => {
    if (r.year == null) return includeUndated.value
    if (temporalMode.value === 'cumulative') return r.year <= e
    return r.year >= s && r.year <= e
  })
})

const hasActiveFilters = computed(() => {
  return (
    activeDocTypes.value.length < 4 ||
    !!filterLanguage.value ||
    !!filterTranslator.value ||
    !!filterNationality.value ||
    !!filterGenre.value ||
    !!filterCarrier.value ||
    !!storyQuery.value ||
    !!selectedStory.value ||
    timelineStart.value !== dataMinYear.value ||
    timelineEnd.value !== dataMaxYear.value
  )
})

// Build Geo Clusters according to effectiveScale and Layer deduplication rules
const markerClusters = computed<MarkerCluster[]>(() => {
  const sc = effectiveScale.value
  const buckets = new Map<
    string,
    {
      key: string
      label: string
      country: string
      lat: number
      lng: number
      pubGroups: Map<string, ClusterPubGroup>
      storySeen: Set<string>
      storyRecords: LiaozhaiMapRecord[]
    }
  >()

  for (const r of matchedRawRecords.value) {
    const key = sc === 'country' ? `C:${r.country_norm}` : `P:${r.country_norm}::${r.city_norm}`
    const lat = sc === 'country' ? r.country_lat : r.city_lat
    const lng = sc === 'country' ? r.country_lng : r.city_lng
    const label = sc === 'country' ? r.country_norm : r.city_norm
    if (!lat && !lng) continue

    let b = buckets.get(key)
    if (!b) {
      b = {
        key,
        label,
        country: r.country_norm,
        lat,
        lng,
        pubGroups: new Map(),
        storySeen: new Set(),
        storyRecords: [],
      }
      buckets.set(key, b)
    }

    // Group publications inside bucket
    let pg = b.pubGroups.get(r.pub_id)
    if (!pg) {
      pg = { pubId: r.pub_id, rep: r, stories: [] }
      b.pubGroups.set(r.pub_id, pg)
    }
    pg.stories.push(r)

    // Deduplicate story records inside bucket by (pub_id, story_canonical)
    const storySig = `${r.pub_id}::${r.story_canonical}`
    if (!b.storySeen.has(storySig)) {
      b.storySeen.add(storySig)
      b.storyRecords.push(r)
    }
  }

  const clusters: MarkerCluster[] = []
  for (const b of buckets.values()) {
    const byType: Record<LiaozhaiDocType, number> = {
      chinese_original: 0,
      foreign_translation: 0,
      foreign_adaptation: 0,
      chinese_retranslation: 0,
    }
    const pubs = [...b.pubGroups.values()].sort((x, y) => (x.rep.year || 9999) - (y.rep.year || 9999))
    const stories = [...b.storyRecords].sort((x, y) => (x.year || 9999) - (y.year || 9999))

    if (layer.value === 'publications') {
      for (const pg of pubs) {
        byType[pg.rep.doc_type] = (byType[pg.rep.doc_type] || 0) + 1
      }
      clusters.push({
        key: b.key,
        scale: sc,
        label: b.label,
        country: b.country,
        lat: b.lat,
        lng: b.lng,
        total: pubs.length,
        byType,
        records: stories,
        publications: pubs,
      })
    } else {
      for (const st of stories) {
        byType[st.doc_type] = (byType[st.doc_type] || 0) + 1
      }
      clusters.push({
        key: b.key,
        scale: sc,
        label: b.label,
        country: b.country,
        lat: b.lat,
        lng: b.lng,
        total: stories.length,
        byType,
        records: stories,
        publications: pubs,
      })
    }
  }

  return clusters.sort((a, b) => b.total - a.total)
})

const totalMetricCount = computed(() =>
  markerClusters.value.reduce((acc, c) => acc + c.total, 0)
)

const selectedCluster = computed(() => {
  if (!selectedClusterKey.value) return null
  return markerClusters.value.find((c) => c.key === selectedClusterKey.value) || null
})

function clusterFirstYear(c: MarkerCluster): number | null {
  let minY: number | null = null
  for (const r of c.records) {
    if (r.year != null && (minY == null || r.year < minY)) minY = r.year
  }
  return minY
}

function dedupCount(recs: LiaozhaiMapRecord[]): number {
  const s = new Set<string>()
  for (const r of recs) {
    s.add(layer.value === 'publications' ? r.pub_id : `${r.pub_id}::${r.story_canonical}`)
  }
  return s.size
}

function formatYearSpan(recs: LiaozhaiMapRecord[]): { first: number | null; last: number | null; text: string } {
  const yrs = recs.map((r) => r.year).filter((y): y is number => y != null)
  if (!yrs.length) return { first: null, last: null, text: '年代未标明' }
  const first = Math.min(...yrs)
  const last = Math.max(...yrs)
  return { first, last, text: first === last ? `${first} 年` : `${first} — ${last} 年` }
}

const diffusionRoutes = computed<DiffusionRoute[]>(() => {
  if (routeMode.value === 'off' || markerClusters.value.length < 2) return []
  const clusters = markerClusters.value
  const sc = effectiveScale.value

  // Locate China Origin hub (prefer mother-edition cluster, fallback to China cluster or Shandong Zichuan origin)
  const originCluster =
    clusters.find((c) => c.country === '中国' && (c.byType.chinese_original || 0) > 0) ||
    clusters.find((c) => c.country === '中国') ||
    null

  const originLat = originCluster ? originCluster.lat : sc === 'country' ? 35.8617 : 36.6431
  const originLng = originCluster ? originCluster.lng : sc === 'country' ? 104.1954 : 117.9665
  const originKey = originCluster ? originCluster.key : '__origin_china__'
  const originLabel = originCluster ? originCluster.label : '中国（原典源头）'

  const routes: DiffusionRoute[] = []

  if (routeMode.value === 'chronological') {
    // Sort active clusters strictly by earliest attested year (China Origin first)
    const timed = clusters
      .map((c) => ({ cluster: c, fy: c.key === originKey ? 1766 : clusterFirstYear(c) }))
      .filter((x) => x.fy != null)
      .sort((a, b) => (a.fy as number) - (b.fy as number))

    // In city scale, focus chronological path on primary national/major nodes to keep sequence crisp
    const seq: Array<{ cluster: MarkerCluster; fy: number }> = []
    const seenCountries = new Set<string>()
    for (const item of timed) {
      if (sc === 'city' && seenCountries.has(item.cluster.country) && seq.length > 1) continue
      seenCountries.add(item.cluster.country)
      seq.push({ cluster: item.cluster, fy: item.fy as number })
      if (seq.length >= 16) break
    }

    for (let i = 0; i < seq.length - 1; i += 1) {
      const from = seq[i].cluster
      const to = seq[i + 1].cluster
      const recs = to.records
      const span = formatYearSpan(recs)
      routes.push({
        key: `chrono_${from.key}__${to.key}`,
        fromKey: from.key,
        toKey: to.key,
        fromLabel: from.label,
        toLabel: to.label,
        fromLat: from.lat,
        fromLng: from.lng,
        toLat: to.lat,
        toLng: to.lng,
        kind: 'chronological',
        kindLabel: `历时传播阶次 #${i + 1}`,
        color: '#7c3aed',
        tint: '#ede9fe',
        count: dedupCount(recs),
        firstYear: seq[i + 1].fy,
        lastYear: span.last,
        yearSpan: span.text,
        badgeText: `#${i + 1} · ${seq[i + 1].fy}年`,
        rationale: `按全球首次刊行纪年排序，第 ${i + 1} 级跨区域传播重心由「${from.label}」（${seq[i].fy === 1766 ? '清代原典' : `${seq[i].fy}年`}）推进至「${to.label}」（首见 ${seq[i + 1].fy} 年，累计 ${dedupCount(recs)} 项）。`,
        records: recs,
        curveSign: i % 2 === 0 ? 1 : -0.8,
      })
    }
    return routes
  }

  // Comprehensive Hub-and-Spoke + Cross-Type + Return-Flow network ('all')
  if (sc === 'country') {
    for (const c of clusters) {
      if (c.key === originKey) continue
      const transRecs = c.records.filter((r) => r.doc_type === 'foreign_translation')
      if (transRecs.length) {
        const span = formatYearSpan(transRecs)
        const n = dedupCount(transRecs)
        routes.push({
          key: `tr_${originKey}__${c.key}`,
          fromKey: originKey,
          toKey: c.key,
          fromLabel: originLabel,
          toLabel: c.label,
          fromLat: originLat,
          fromLng: originLng,
          toLat: c.lat,
          toLng: c.lng,
          kind: 'source_translation',
          kindLabel: '源典外译扩散',
          color: '#2563eb',
          tint: '#dbeafe',
          count: n,
          firstYear: span.first,
          lastYear: span.last,
          yearSpan: span.text,
          badgeText: span.first ? `${span.first}起 · ${n}` : `${n}`,
          rationale: `中国《聊斋》原典向「${c.label}」的外文译介主干流向，共收录 ${n} 项去重译本记录（时间跨度 ${span.text}），主要语种：${[...new Set(transRecs.map((r) => r.language))].join('、')}。`,
          records: transRecs,
          curveSign: c.lng < originLng ? 1 : -1,
        })
      }

      const adaptRecs = c.records.filter((r) => r.doc_type === 'foreign_adaptation')
      if (adaptRecs.length) {
        const span = formatYearSpan(adaptRecs)
        const n = dedupCount(adaptRecs)
        const genres = [...new Set(adaptRecs.map((r) => r.genre_raw).filter(Boolean))].join('、') || '跨媒介改编'
        routes.push({
          key: `ad_${originKey}__${c.key}`,
          fromKey: originKey,
          toKey: c.key,
          fromLabel: originLabel,
          toLabel: c.label,
          fromLat: originLat,
          fromLng: originLng,
          toLat: c.lat,
          toLng: c.lng,
          kind: 'adaptation',
          kindLabel: '外文跨界改编流',
          color: '#d97706',
          tint: '#fef3c7',
          count: n,
          firstYear: span.first,
          lastYear: span.last,
          yearSpan: span.text,
          badgeText: `改编(${genres})·${n}`,
          rationale: `「${c.label}」基于《聊斋》故事展开的跨文化再创作与改编扩散（涉及体裁：${genres}，共 ${n} 项，时间跨度 ${span.text}）。`,
          records: adaptRecs,
          curveSign: c.lng < originLng ? -1.35 : 1.35,
        })
      }
    }
  } else {
    // City scale: 1) Domestic hubs from Zichuan/Origin -> Shanghai/Beijing/Hong Kong
    //             2) Origin -> Primary anchor city of each overseas country
    //             3) Anchor city -> Satellite publishing cities inside the same country
    const byCountry = new Map<string, MarkerCluster[]>()
    for (const c of clusters) {
      if (!byCountry.has(c.country)) byCountry.set(c.country, [])
      byCountry.get(c.country)!.push(c)
    }

    const chinaCities = (byCountry.get('中国') || []).filter((c) => c.key !== originKey)
    for (const cc of chinaCities.slice(0, 6)) {
      const span = formatYearSpan(cc.records)
      const n = dedupCount(cc.records)
      routes.push({
        key: `dom_${originKey}__${cc.key}`,
        fromKey: originKey,
        toKey: cc.key,
        fromLabel: originLabel,
        toLabel: cc.label,
        fromLat: originLat,
        fromLng: originLng,
        toLat: cc.lat,
        toLng: cc.lng,
        kind: 'domestic_relay',
        kindLabel: '本土刻本/译刊枢纽转发',
        color: '#dc2626',
        tint: '#fee2e2',
        count: n,
        firstYear: span.first,
        lastYear: span.last,
        yearSpan: span.text,
        badgeText: span.first ? `${span.first}` : `${n}`,
        rationale: `原典由「${originLabel}」汇流至中国近代重要外文与双语出版口岸「${cc.label}」（${span.text}，共 ${n} 项），并由该口岸向外辐射海外出版网络。`,
        records: cc.records,
        curveSign: 1,
      })
    }

    // Choose dispatch hub for overseas export (prefer 上海 or origin)
    const dispatchCity =
      clusters.find((c) => c.label.includes('上海')) ||
      clusters.find((c) => c.label.includes('北京')) ||
      originCluster
    const dispLat = dispatchCity ? dispatchCity.lat : originLat
    const dispLng = dispatchCity ? dispatchCity.lng : originLng
    const dispKey = dispatchCity ? dispatchCity.key : originKey
    const dispLabel = dispatchCity ? dispatchCity.label : originLabel

    for (const [country, list] of byCountry.entries()) {
      if (country === '中国') continue
      // Pick anchor city: highest count among cities in this country
      const sorted = [...list].sort((a, b) => b.total - a.total)
      const anchor = sorted[0]
      const spanA = formatYearSpan(anchor.records)
      const nA = dedupCount(anchor.records)
      const hasAdaptOnly = anchor.byType.foreign_adaptation > 0 && anchor.byType.foreign_translation === 0
      routes.push({
        key: `ov_${dispKey}__${anchor.key}`,
        fromKey: dispKey,
        toKey: anchor.key,
        fromLabel: dispLabel,
        toLabel: anchor.label,
        fromLat: dispLat,
        fromLng: dispLng,
        toLat: anchor.lat,
        toLng: anchor.lng,
        kind: hasAdaptOnly ? 'adaptation' : 'source_translation',
        kindLabel: hasAdaptOnly ? '外文跨界改编流' : '源典外译主干线',
        color: hasAdaptOnly ? '#d97706' : '#2563eb',
        tint: hasAdaptOnly ? '#fef3c7' : '#dbeafe',
        count: nA,
        firstYear: spanA.first,
        lastYear: spanA.last,
        yearSpan: spanA.text,
        badgeText: spanA.first ? `${spanA.first} · ${nA}` : `${nA}`,
        rationale: `由「${dispLabel}」辐射至${country}核心传播中心「${anchor.label}」（共 ${nA} 项，时间跨度 ${spanA.text}）。`,
        records: anchor.records,
        curveSign: anchor.lng < dispLng ? 1 : -1,
      })

      // Regional city relays within the same country (top 4 satellite cities per country to keep crisp)
      for (const sat of sorted.slice(1, 5)) {
        const spanS = formatYearSpan(sat.records)
        const nS = dedupCount(sat.records)
        routes.push({
          key: `rel_${anchor.key}__${sat.key}`,
          fromKey: anchor.key,
          toKey: sat.key,
          fromLabel: anchor.label,
          toLabel: sat.label,
          fromLat: anchor.lat,
          fromLng: anchor.lng,
          toLat: sat.lat,
          toLng: sat.lng,
          kind: sat.byType.foreign_adaptation > sat.byType.foreign_translation ? 'adaptation' : 'source_translation',
          kindLabel: `${country}境内区域扩散`,
          color: '#0284c7',
          tint: '#e0f2fe',
          count: nS,
          firstYear: spanS.first,
          lastYear: spanS.last,
          yearSpan: spanS.text,
          badgeText: `${nS}`,
          rationale: `在${country}语境内部由主中心「${anchor.label}」向区域出版城市「${sat.label}」扩展传播（${spanS.text}，共 ${nS} 项）。`,
          records: sat.records,
          curveSign: 0.9,
        })
      }
    }
  }

  // Bidirectional Cultural Return Flow: Overseas Sinology -> Chinese Retranslation (e.g. 俄罗斯 -> 中国 2003 阎国栋等回译)
  const retranslationRecs = matchedRawRecords.value.filter((r) => r.doc_type === 'chinese_retranslation')
  if (retranslationRecs.length) {
    const russiaHub =
      clusters.find((c) => c.label.includes('莫斯科')) ||
      clusters.find((c) => c.country === '俄罗斯') ||
      null
    if (russiaHub) {
      const spanR = formatYearSpan(retranslationRecs)
      const nR = dedupCount(retranslationRecs)
      routes.push({
        key: `ret_${russiaHub.key}__${originKey}`,
        fromKey: russiaHub.key,
        toKey: originKey,
        fromLabel: russiaHub.label,
        toLabel: originLabel,
        fromLat: russiaHub.lat,
        fromLng: russiaHub.lng,
        toLat: originLat,
        toLng: originLng,
        kind: 'retranslation',
        kindLabel: '海外汉学中文回译（回流）',
        color: '#059669',
        tint: '#d1fae5',
        count: nR,
        firstYear: spanR.first,
        lastYear: spanR.last,
        yearSpan: spanR.text,
        badgeText: `回译 · ${spanR.first || '2003'}`,
        rationale: `体现中俄《聊斋》传播的双向文化回流：由「${russiaHub.label}」俄苏汉学译注成果回译反哺至「${originLabel}」（${spanR.text}，共 ${nR} 项，译者如 ${[...new Set(retranslationRecs.map((r) => r.translator))].join('、')}）。`,
        records: retranslationRecs,
        curveSign: -1.45,
      })
    }
  }

  return routes
})

const selectedRoute = computed(() => {
  if (!selectedRouteKey.value) return null
  return diffusionRoutes.value.find((r) => r.key === selectedRouteKey.value) || null
})

const selectedClusterRoutes = computed(() => {
  const c = selectedCluster.value
  if (!c) return []
  return diffusionRoutes.value.filter((r) => r.fromKey === c.key || r.toKey === c.key)
})

const filteredInspectorPublications = computed(() => {
  const c = selectedCluster.value
  if (!c) return []
  const q = inspectorSearch.value.trim().toLowerCase()
  if (!q) return c.publications
  return c.publications.filter(
    (p) =>
      p.rep.work_title.toLowerCase().includes(q) ||
      p.rep.translator.toLowerCase().includes(q) ||
      p.rep.publisher.toLowerCase().includes(q) ||
      p.stories.some(
        (s) => s.raw_story.toLowerCase().includes(q) || s.story_canonical.toLowerCase().includes(q)
      )
  )
})

const filteredInspectorStories = computed(() => {
  const c = selectedCluster.value
  if (!c) return []
  const q = inspectorSearch.value.trim().toLowerCase()
  if (!q) return c.records
  return c.records.filter(
    (r) =>
      r.raw_story.toLowerCase().includes(q) ||
      r.story_canonical.toLowerCase().includes(q) ||
      r.work_title.toLowerCase().includes(q) ||
      r.translator.toLowerCase().includes(q)
  )
})

// Annual Curve Series (respecting active layer dedup rule & cross-filters)
const annualSeriesData = computed(() => {
  const mn = dataMinYear.value
  const mx = dataMaxYear.value
  const yearBuckets = new Map<number, Set<string>>()
  for (let y = mn; y <= mx; y += 1) yearBuckets.set(y, new Set())

  for (const r of dimensionFilteredRecords.value) {
    if (r.year == null || r.year < mn || r.year > mx) continue
    const sig =
      layer.value === 'publications'
        ? `${r.pub_id}`
        : `${r.pub_id}::${r.story_canonical}`
    yearBuckets.get(r.year)?.add(sig)
  }

  const years: number[] = []
  const counts: number[] = []
  let running = 0
  const cumulativeCounts: number[] = []

  for (let y = mn; y <= mx; y += 1) {
    years.push(y)
    const c = yearBuckets.get(y)?.size || 0
    counts.push(c)
    running += c
    cumulativeCounts.push(running)
  }
  return { years, counts, cumulativeCounts }
})

// Second ECharts Analytics Data: Decade x Language Wave Matrix OR Canonical Story x Language Heatmap
const patternDiscoveryData = computed(() => {
  const recs = dimensionFilteredRecords.value

  if (patternChartMode.value === 'decade_lang') {
    const langTotal = new Map<string, number>()
    for (const r of recs) {
      if (!r.language || r.year == null) continue
      const k = layer.value === 'publications' ? r.pub_id : `${r.pub_id}::${r.story_canonical}`
      // Track approximate volume for top language selection
      langTotal.set(r.language, (langTotal.get(r.language) || 0) + 1)
    }
    const topLangs = [...langTotal.entries()]
      .sort((a, b) => b[1] - a[1])
      .slice(0, 9)
      .map(([name]) => name)
      .reverse()

    const years = recs.map((r) => r.year).filter((y): y is number => y != null)
    const minD = years.length ? Math.floor(Math.min(...years) / 10) * 10 : 1830
    const maxD = years.length ? Math.floor(Math.max(...years) / 10) * 10 : 2020
    const decades: number[] = []
    for (let d = minD; d <= maxD; d += 10) decades.push(d)
    const decadeLabels = decades.map((d) => `${d}s`)

    const cellMap = new Map<string, { sigs: Set<string>; byType: Record<LiaozhaiDocType, number> }>()
    for (const r of recs) {
      if (r.year == null || !topLangs.includes(r.language)) continue
      const dec = Math.floor(r.year / 10) * 10
      const key = `${dec}::${r.language}`
      let entry = cellMap.get(key)
      if (!entry) {
        entry = {
          sigs: new Set(),
          byType: {
            chinese_original: 0,
            foreign_translation: 0,
            foreign_adaptation: 0,
            chinese_retranslation: 0,
          },
        }
        cellMap.set(key, entry)
      }
      const sig = layer.value === 'publications' ? r.pub_id : `${r.pub_id}::${r.story_canonical}`
      if (!entry.sigs.has(sig)) {
        entry.sigs.add(sig)
        entry.byType[r.doc_type] = (entry.byType[r.doc_type] || 0) + 1
      }
    }

    const points: Array<{
      value: [number, number, number]
      decade: number
      lang: string
      domType: LiaozhaiDocType
      color: string
    }> = []
    let maxVal = 1
    let peakInfo = ''
    let peakCnt = 0

    decades.forEach((d, dx) => {
      topLangs.forEach((lang, ly) => {
        const cell = cellMap.get(`${d}::${lang}`)
        if (!cell || !cell.sigs.size) return
        const cnt = cell.sigs.size
        maxVal = Math.max(maxVal, cnt)
        let domType: LiaozhaiDocType = 'foreign_translation'
        let domMax = -1
        for (const dt of DOC_TYPE_CONFIG) {
          if ((cell.byType[dt.key] || 0) > domMax) {
            domMax = cell.byType[dt.key] || 0
            domType = dt.key
          }
        }
        if (cnt > peakCnt) {
          peakCnt = cnt
          peakInfo = `重心峰值：${d}s ${lang} (${cnt}${layer.value === 'publications' ? '种' : '篇次'})`
        }
        points.push({
          value: [dx, ly, cnt],
          decade: d,
          lang,
          domType,
          color: docTypeColor(domType),
        })
      })
    })

    return {
      mode: 'decade_lang' as const,
      xLabels: decadeLabels,
      yLabels: topLangs,
      points,
      maxVal,
      insight: peakInfo,
    }
  }

  // View 2: Canonical Sub-story x Language Cross-Cultural Preference Matrix
  const storyMap = new Map<string, Set<string>>()
  const langMap = new Map<string, Set<string>>()
  for (const r of recs) {
    if (!r.story_canonical || r.story_canonical.includes('全本') || r.story_canonical.includes('选本')) continue
    const sig = `${r.pub_id}::${r.story_canonical}`
    if (!storyMap.has(r.story_canonical)) storyMap.set(r.story_canonical, new Set())
    storyMap.get(r.story_canonical)!.add(sig)
    if (r.language) {
      if (!langMap.has(r.language)) langMap.set(r.language, new Set())
      langMap.get(r.language)!.add(sig)
    }
  }

  const topStories = [...storyMap.entries()]
    .sort((a, b) => b[1].size - a[1].size)
    .slice(0, 9)
    .map(([name]) => name)
    .reverse()
  const topLangs = [...langMap.entries()]
    .sort((a, b) => b[1].size - a[1].size)
    .slice(0, 8)
    .map(([name]) => name)

  const cellCounts = new Map<string, Set<string>>()
  for (const r of recs) {
    if (!topStories.includes(r.story_canonical) || !topLangs.includes(r.language)) continue
    const k = `${r.language}::${r.story_canonical}`
    if (!cellCounts.has(k)) cellCounts.set(k, new Set())
    cellCounts.get(k)!.add(`${r.pub_id}::${r.story_canonical}`)
  }

  const heatData: Array<[number, number, number]> = []
  let maxVal = 1
  for (let lx = 0; lx < topLangs.length; lx += 1) {
    for (let sy = 0; sy < topStories.length; sy += 1) {
      const n = cellCounts.get(`${topLangs[lx]}::${topStories[sy]}`)?.size || 0
      maxVal = Math.max(maxVal, n)
      heatData.push([lx, sy, n])
    }
  }

  const broadestStory = topStories.length ? topStories[topStories.length - 1] : ''
  const broadestLangs = broadestStory
    ? topLangs.filter((l) => (cellCounts.get(`${l}::${broadestStory}`)?.size || 0) > 0).length
    : 0

  return {
    mode: 'story_lang' as const,
    xLabels: topLangs,
    yLabels: topStories,
    heatData,
    maxVal,
    insight: broadestStory ? `高频焦点：《${broadestStory}》跨 ${broadestLangs} 语种传播` : '',
  }
})

const patternDiscoveryInsight = computed(() => patternDiscoveryData.value.insight || '')

function docTypeColor(dt: LiaozhaiDocType): string {
  return DOC_TYPE_MAP[dt]?.color || '#2563eb'
}

function docTypeTint(dt: LiaozhaiDocType): string {
  return DOC_TYPE_MAP[dt]?.tint || '#dbeafe'
}

function toggleDocType(dt: LiaozhaiDocType) {
  const idx = activeDocTypes.value.indexOf(dt)
  if (idx >= 0) {
    if (activeDocTypes.value.length === 1) return
    activeDocTypes.value = activeDocTypes.value.filter((x) => x !== dt)
  } else {
    activeDocTypes.value = [...activeDocTypes.value, dt]
  }
}

function togglePubExpand(pubId: string) {
  expandedPubIds.value = {
    ...expandedPubIds.value,
    [pubId]: !expandedPubIds.value[pubId],
  }
}

function resetAllFilters() {
  activeDocTypes.value = [
    'chinese_original',
    'foreign_translation',
    'foreign_adaptation',
    'chinese_retranslation',
  ]
  filterLanguage.value = ''
  filterTranslator.value = ''
  filterNationality.value = ''
  filterGenre.value = ''
  filterCarrier.value = ''
  storyQuery.value = ''
  selectedStory.value = ''
  resetTimeline()
}

function resetTimeline() {
  stopPlay()
  timelineStart.value = dataMinYear.value
  timelineEnd.value = dataMaxYear.value
}

function stopPlay() {
  if (playTimer != null) {
    window.clearInterval(playTimer)
    playTimer = null
  }
  isPlaying.value = false
}

function togglePlay() {
  if (isPlaying.value) {
    stopPlay()
    return
  }
  if (timelineEnd.value >= dataMaxYear.value) {
    timelineEnd.value = Math.max(dataMinYear.value, timelineStart.value)
  }
  isPlaying.value = true
  playTimer = window.setInterval(() => {
    if (timelineEnd.value >= dataMaxYear.value) {
      stopPlay()
      return
    }
    // Step cleanly by 2 years so 1835..2022 finishes in ~20s dynamically
    timelineEnd.value = Math.min(dataMaxYear.value, timelineEnd.value + 2)
  }, 240)
}

async function onFilePicked(ev: Event) {
  const input = ev.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return
  uploadStatusMsg.value = ''
  uploadStatusIsError.value = false
  try {
    let ok = true
    if (props.uploadAction) {
      ok = await props.uploadAction(file, uploadMode.value)
    } else {
      emit('upload', file, uploadMode.value)
    }
    if (ok) {
      uploadStatusMsg.value = `已成功导入「${file.name}」并重绘地图（模式：${uploadMode.value === 'replace' ? '覆盖替换' : '追加合并'}）。`
      selectedClusterKey.value = ''
    } else {
      uploadStatusIsError.value = true
      uploadStatusMsg.value = '表格解析或导入失败，请检查表头字段与文件格式'
    }
  } catch (err: any) {
    uploadStatusIsError.value = true
    uploadStatusMsg.value = err?.message || '表格解析失败'
  } finally {
    if (fileInputRef.value) fileInputRef.value.value = ''
  }
}

function handleResetDataset() {
  selectedClusterKey.value = ''
  uploadStatusMsg.value = ''
  emit('reset')
}

function focusRoute(key: string) {
  selectedClusterKey.value = ''
  selectedRouteKey.value = key
}

function askAgentAboutRoute() {
  const rt = selectedRoute.value
  if (!rt) return
  const sampleTitles = rt.records
    .slice(0, 6)
    .map((r) => `${r.year || '无年份'}《${r.work_title}》(${r.translator})`)
    .join('；')
  const prompt = `请结合全库数字人文语料与《聊斋志异》传播地图，深入解析「${rt.fromLabel} ➔ ${rt.toLabel}」这一「${rt.kindLabel}」传播路径（时间跨度：${rt.yearSpan}，共 ${rt.count} 项去重记录，代表文献：${sampleTitles}），重点阐释其传播动因、译介参照脉络与跨文化演绎规律。`
  emit('ask-agent', prompt)
}
function askAgentAboutNode() {
  const c = selectedCluster.value
  if (!c) return
  const sampleTitles = c.publications
    .slice(0, 6)
    .map((p) => `${p.rep.year || '无年份'}《${p.rep.work_title}》(${p.rep.translator})`)
    .join('；')
  const prompt = `请结合全库数字人文语料与《聊斋志异》全球传播数据，深入分析「${c.label}」节点（${c.scale === 'country' ? '国家' : '城市'}）在 ${
    temporalMode.value === 'cumulative' ? `截至 ${timelineEnd.value} 年` : `${timelineStart.value}–${timelineEnd.value} 年`
  } 的《聊斋志异》出版与译介脉络（共 ${c.total} 项，代表书目：${sampleTitles}），重点讨论主要译者、母本/译本/改编本结构及其跨文化传播影响。`
  emit('ask-agent', prompt)
}

function pieRadiusForCluster(cluster: MarkerCluster, maxTotal: number): number {
  const ratio = Math.sqrt(Math.max(1, cluster.total) / Math.max(1, maxTotal))
  if (mapZoom.value <= 2) return Math.round(6 + ratio * 11)
  if (mapZoom.value <= 4) return Math.round(7 + ratio * 13)
  return Math.round(8 + ratio * 15)
}

function dominantTypeColor(cluster: MarkerCluster): string {
  let best: LiaozhaiDocType = 'foreign_translation'
  let bestVal = -1
  for (const d of DOC_TYPE_CONFIG) {
    if ((cluster.byType[d.key] || 0) > bestVal) {
      bestVal = cluster.byType[d.key] || 0
      best = d.key
    }
  }
  return docTypeColor(best)
}

function shortPlaceName(label: string): string {
  return label.replace(/（.*?）/g, '').trim()
}

function buildAcademicSymbolHtml(cluster: MarkerCluster, maxTotal: number, selected: boolean): {
  html: string
  size: number
  r: number
} {
  const r = pieRadiusForCluster(cluster, maxTotal)
  const domColor = dominantTypeColor(cluster)
  const pad = symbolMode.value === 'halo' ? Math.max(6, Math.round(r * 0.55)) : 5
  const size = (r + pad) * 2
  const cx = r + pad
  const cy = r + pad

  let shapes = ''
  if (symbolMode.value === 'halo') {
    const outerR = Math.round(r * 1.42)
    shapes = `
      <circle cx="${cx}" cy="${cy}" r="${outerR}" fill="${domColor}" fill-opacity="0.16" />
      <circle cx="${cx}" cy="${cy}" r="${r}" fill="${domColor}" fill-opacity="0.58" stroke="#ffffff" stroke-width="1.3" />
      <circle cx="${cx}" cy="${cy}" r="${Math.max(2.6, Math.min(4.2, r * 0.25))}" fill="#ffffff" />
    `
  } else {
    // Academic Proportional Pie Points at exact geographic anchor
    shapes += `<circle cx="${cx}" cy="${cy}" r="${r + 3}" fill="${domColor}" fill-opacity="0.15" />`
    const slices = DOC_TYPE_CONFIG.filter((d) => (cluster.byType[d.key] || 0) > 0)
    if (slices.length <= 1) {
      const col = slices[0]?.color || domColor
      shapes += `<circle cx="${cx}" cy="${cy}" r="${r}" fill="${col}" fill-opacity="0.92" stroke="#ffffff" stroke-width="1.4" />`
    } else {
      let startAngle = -Math.PI / 2
      for (const s of slices) {
        const cnt = cluster.byType[s.key] || 0
        const frac = cnt / Math.max(1, cluster.total)
        const endAngle = startAngle + frac * Math.PI * 2
        const x1 = cx + r * Math.cos(startAngle)
        const y1 = cy + r * Math.sin(startAngle)
        const x2 = cx + r * Math.cos(endAngle)
        const y2 = cy + r * Math.sin(endAngle)
        const largeArc = frac > 0.5 ? 1 : 0
        shapes += `<path d="M ${cx} ${cy} L ${x1.toFixed(2)} ${y1.toFixed(2)} A ${r} ${r} 0 ${largeArc} 1 ${x2.toFixed(2)} ${y2.toFixed(2)} Z" fill="${s.color}" fill-opacity="0.92" stroke="#ffffff" stroke-width="0.95" />`
        startAngle = endAngle
      }
    }
    if (r >= 11) {
      const ir = Math.min(8.5, Math.round(r * 0.44))
      shapes += `
        <circle cx="${cx}" cy="${cy}" r="${ir}" fill="#ffffff" fill-opacity="0.94" />
        <text x="${cx}" y="${cy + 3}" text-anchor="middle" font-size="${r >= 15 ? 9.5 : 8.5}" font-weight="800" fill="#0f172a">${cluster.total}</text>
      `
    }
  }

  const halo = selected
    ? `<circle cx="${cx}" cy="${cy}" r="${r + 3.5}" fill="none" stroke="#1d4ed8" stroke-width="2" stroke-dasharray="3 2" />`
    : ''

  const html = `
    <div class="lz-sym-wrap ${selected ? 'is-selected' : ''}">
      <svg width="${size}" height="${size}" viewBox="0 0 ${size} ${size}" class="lz-pie-svg">
        ${halo}
        ${shapes}
      </svg>
    </div>
  `
  return { html, size, r }
}

function buildBadgeAnchorHtml(
  cluster: MarkerCluster,
  maxTotal: number,
  selected: boolean,
  showCard: boolean
): string {
  const domColor = dominantTypeColor(cluster)
  const r = pieRadiusForCluster(cluster, maxTotal)
  const dotSize = Math.max(7, Math.min(13, Math.round(r * 0.8)))
  const dotHtml = `<span class="lz-anchor-pin" style="width:${dotSize}px;height:${dotSize}px;background:${domColor}"></span>`
  if (!showCard) {
    return `<div class="lz-badge-anchor ${selected ? 'is-selected' : ''}">${dotHtml}</div>`
  }
  const segs = DOC_TYPE_CONFIG.filter((d) => (cluster.byType[d.key] || 0) > 0)
    .map((d) => {
      const pct = (((cluster.byType[d.key] || 0) / Math.max(1, cluster.total)) * 100).toFixed(1)
      return `<span class="lz-bar-seg" style="width:${pct}%;background:${d.color}"></span>`
    })
    .join('')
  return `
    <div class="lz-badge-anchor ${selected ? 'is-selected' : ''}">
      ${dotHtml}
      <div class="lz-pin-card lz-pin-float">
        <div class="lz-pin-top">
          <span class="lz-pin-name">${shortPlaceName(cluster.label)}</span>
          <span class="lz-pin-num">${cluster.total}</span>
        </div>
        <div class="lz-pin-bar">${segs}</div>
      </div>
    </div>
  `
}

interface PlacedRect {
  x1: number
  y1: number
  x2: number
  y2: number
}

function rectsOverlap(a: PlacedRect, b: PlacedRect, pad = 2): boolean {
  return !(a.x2 + pad < b.x1 || a.x1 - pad > b.x2 || a.y2 + pad < b.y1 || a.y1 - pad > b.y2)
}

function buildCurvedArcPoints(
  lat1: number,
  lng1: number,
  lat2: number,
  lng2: number,
  curveSign = 1
): Array<[number, number]> {
  const pts: Array<[number, number]> = []
  const dLat = lat2 - lat1
  const dLng = lng2 - lng1
  const dist = Math.hypot(dLat, dLng)
  const arch = Math.min(24, Math.max(3, dist * 0.22)) * curveSign
  const norm = dist || 1
  const ctrlLat = (lat1 + lat2) / 2 + Math.abs(dLng / norm) * arch * 0.85 + (dLat / norm) * 1.5
  const ctrlLng = (lng1 + lng2) / 2 - (dLat / norm) * arch * 0.5
  const steps = 32
  for (let i = 0; i <= steps; i += 1) {
    const t = i / steps
    const u = 1 - t
    pts.push([
      u * u * lat1 + 2 * u * t * ctrlLat + t * t * lat2,
      u * u * lng1 + 2 * u * t * ctrlLng + t * t * lng2,
    ])
  }
  return pts
}

function renderRoutes() {
  if (!mapInstance || !routeGroup) return
  routeGroup.clearLayers()
  const routes = diffusionRoutes.value
  if (!routes.length) return

  const focusNode = selectedClusterKey.value
  const activeRoute = selectedRouteKey.value || hoveredRouteKey.value
  const maxTotal = markerClusters.value.reduce((mx, c) => Math.max(mx, c.total), 1)
  const clusterByKey = new Map(markerClusters.value.map((c) => [c.key, c]))

  for (const rt of routes) {
    const [p1Lat, p1Lng] = projectToBasemap(rt.fromLat, rt.fromLng, basemap.value)
    const [p2Lat, p2Lng] = projectToBasemap(rt.toLat, rt.toLng, basemap.value)
    const arcPts = buildCurvedArcPoints(p1Lat, p1Lng, p2Lat, p2Lng, rt.curveSign)

    const touchesFocusNode = !focusNode || rt.fromKey === focusNode || rt.toKey === focusNode
    const isSelected = activeRoute === rt.key
    const baseOpacity = isSelected ? 0.94 : focusNode ? (touchesFocusNode ? 0.85 : 0.12) : 0.56
    const weight = isSelected ? 3.2 : Math.min(2.4, 1.25 + Math.log1p(rt.count) * 0.42)
    const isDashed = rt.kind === 'retranslation' || rt.kind === 'adaptation'

    const line = L.polyline(arcPts, {
      color: rt.color,
      weight,
      opacity: baseOpacity,
      dashArray: isDashed ? '5 4' : undefined,
      className: isSelected ? 'lz-flow-arc is-active' : 'lz-flow-arc',
    })

    line.on('click', (ev: L.LeafletMouseEvent) => {
      L.DomEvent.stopPropagation(ev)
      focusRoute(rt.key)
    })
    line.on('mouseover', () => {
      hoveredRouteKey.value = rt.key
      line.setStyle({ weight: weight + 1.4, opacity: 0.96 })
    })
    line.on('mouseout', () => {
      if (hoveredRouteKey.value === rt.key) hoveredRouteKey.value = ''
      line.setStyle({ weight, opacity: baseOpacity })
    })
    line.bindTooltip(
      `<strong>${rt.fromLabel} ➔ ${rt.toLabel}</strong><br/>类型：${rt.kindLabel}<br/>时段：${rt.yearSpan} · 依据 ${rt.count} 项<br/><span style="color:#64748b">点击查看路径文献溯源</span>`,
      { sticky: true }
    )
    line.addTo(routeGroup)

    // Place sleek directional chevron right outside the destination node radius
    const destCluster = clusterByKey.get(rt.toKey)
    const destR = destCluster ? pieRadiusForCluster(destCluster, maxTotal) : 9
    const minBackoff = destR + 7
    const endPx = mapInstance.latLngToLayerPoint(arcPts[arcPts.length - 1])
    let endIdx = arcPts.length - 2
    const minSearchIdx = Math.max(2, Math.floor(arcPts.length * 0.5))
    while (endIdx > minSearchIdx) {
      const candPx = mapInstance.latLngToLayerPoint(arcPts[endIdx])
      if (candPx.distanceTo(endPx) >= minBackoff) break
      endIdx -= 1
    }
    const pPrevPx = mapInstance.latLngToLayerPoint(arcPts[Math.max(0, endIdx - 2)])
    const angleDeg = (Math.atan2(endPx.y - pPrevPx.y, endPx.x - pPrevPx.x) * 180) / Math.PI

    if (touchesFocusNode || isSelected) {
      const arrowIcon = L.divIcon({
        className: 'lz-arrow-icon',
        html: `<div class="lz-arrow-wrap" style="opacity:${Math.max(0.84, baseOpacity)}">
          <svg width="14" height="14" viewBox="0 0 14 14" style="transform:rotate(${angleDeg.toFixed(1)}deg)">
            <path d="M1.5 2.2 L12.5 7 L1.5 11.8 L4.4 7 Z" fill="${rt.color}" stroke="#ffffff" stroke-width="1.1" stroke-linejoin="round"/>
          </svg>
        </div>`,
        iconSize: [14, 14],
        iconAnchor: [7, 7],
      })
      const arrowMarker = L.marker(arcPts[endIdx], { icon: arrowIcon, interactive: true, zIndexOffset: 620 })
      arrowMarker.on('click', () => focusRoute(rt.key))
      arrowMarker.bindTooltip(`${rt.fromLabel} ➔ ${rt.toLabel}（${rt.count}项）`, { direction: 'top' })
      arrowMarker.addTo(routeGroup)

      const showRouteTag =
        isSelected ||
        (!!focusNode && touchesFocusNode) ||
        rt.kind === 'chronological' ||
        rt.kind === 'retranslation'
      if (showRouteTag) {
        const midPt = arcPts[Math.floor(arcPts.length * 0.5)]
        const badgeIcon = L.divIcon({
          className: 'lz-route-badge-icon',
          html: `<span class="lz-route-tag" style="border-color:${rt.color};color:${rt.color}">${rt.badgeText}</span>`,
          iconSize: [72, 18],
          iconAnchor: [36, 9],
        })
        const bm = L.marker(midPt, { icon: badgeIcon, interactive: true, zIndexOffset: 630 })
        bm.on('click', () => focusRoute(rt.key))
        bm.addTo(routeGroup)
      }
    }
  }
}

function renderMarkers() {
  if (!mapInstance || !overlayGroup) return
  renderRoutes()
  overlayGroup.clearLayers()
  const list = markerClusters.value
  const maxTotal = list.reduce((mx, c) => Math.max(mx, c.total), 1)

  // Always anchor every marker at 100% EXACT true geographic coordinates [pLat, pLng]
  // Reserve symbol circles first so cartographic labels never overlap symbols or one another
  const occupied: PlacedRect[] = []
  const projected = list.map((c) => {
    const [pLat, pLng] = projectToBasemap(c.lat, c.lng, basemap.value)
    const pt = mapInstance!.latLngToLayerPoint([pLat, pLng])
    const r = pieRadiusForCluster(c, maxTotal)
    occupied.push({
      x1: pt.x - r - 2,
      y1: pt.y - r - 2,
      x2: pt.x + r + 2,
      y2: pt.y + r + 2,
    })
    return { c, pLat, pLng, px: pt.x, py: pt.y, r }
  })

  // Render circles/dots sorted descending (largest underneath/lower z for clickability of smaller inside larger? No: larger base, smaller on top!)
  const paintOrder = [...projected].sort((a, b) => b.c.total - a.c.total)
  for (const item of paintOrder) {
    const { c, pLat, pLng, px, py, r } = item
    const selected = selectedClusterKey.value === c.key

    if (symbolMode.value === 'badge') {
      const nameStr = shortPlaceName(c.label)
      const estW = Math.max(46, nameStr.length * 11 + String(c.total).length * 7 + 22)
      const cardRect: PlacedRect = {
        x1: px - estW / 2,
        y1: py - 30,
        x2: px + estW / 2,
        y2: py - 6,
      }
      const collides = occupied.some((o) => rectsOverlap(cardRect, o, 3))
      const showCard = selected || !collides
      if (showCard) occupied.push(cardRect)

      const icon = L.divIcon({
        className: 'lz-div-icon lz-div-auto',
        html: buildBadgeAnchorHtml(c, maxTotal, selected, showCard),
        iconSize: [14, 14],
        iconAnchor: [7, 7],
      })
      const marker = L.marker([pLat, pLng], {
        icon,
        zIndexOffset: selected ? 900 : showCard ? 500 + Math.min(300, c.total) : 300,
      })
      marker.on('click', () => {
        selectedRouteKey.value = ''
        selectedClusterKey.value = c.key
        inspectorSearch.value = ''
      })
      marker.bindTooltip(
        `<strong>${c.label}</strong><br/>${layer.value === 'publications' ? '独立出版物' : '子故事'}：${c.total}`,
        { direction: 'top', offset: [0, -8] }
      )
      marker.addTo(overlayGroup)
      continue
    }

    const sym = buildAcademicSymbolHtml(c, maxTotal, selected)
    const icon = L.divIcon({
      className: 'lz-div-icon',
      html: sym.html,
      iconSize: [sym.size, sym.size],
      iconAnchor: [sym.size / 2, sym.size / 2],
    })
    const marker = L.marker([pLat, pLng], {
      icon,
      zIndexOffset: selected ? 900 : 320 + Math.max(0, 300 - Math.min(300, c.total)),
    })
    marker.on('click', () => {
      selectedRouteKey.value = ''
      selectedClusterKey.value = c.key
      inspectorSearch.value = ''
    })
    marker.bindTooltip(
      `<strong>${c.label}</strong><br/>${layer.value === 'publications' ? '独立出版物' : '子故事'}：${c.total}`,
      { direction: 'top', offset: [0, -r] }
    )
    marker.addTo(overlayGroup)

    // 4-direction greedy non-overlapping cartographic label placement (never clipped, exact geographic reference)
    const labelText = `${shortPlaceName(c.label)} ${c.total}`
    const estW = shortPlaceName(c.label).length * 10.5 + String(c.total).length * 6.5 + 10
    const estH = 15
    const gap = r + 5
    const candidates: Array<{ x1: number; y1: number; anchorX: number; anchorY: number; align: string }> = [
      { x1: px + gap, y1: py - estH / 2, anchorX: 0, anchorY: estH / 2, align: 'left' },
      { x1: px - estW / 2, y1: py - gap - estH, anchorX: estW / 2, anchorY: estH, align: 'center' },
      { x1: px - estW / 2, y1: py + gap, anchorX: estW / 2, anchorY: 0, align: 'center' },
      { x1: px - gap - estW, y1: py - estH / 2, anchorX: estW, anchorY: estH / 2, align: 'right' },
    ]

    for (const cand of candidates) {
      const box: PlacedRect = { x1: cand.x1, y1: cand.y1, x2: cand.x1 + estW, y2: cand.y1 + estH }
      // Exclude our own symbol box index? Occupied already prevents touching ANY symbol circle or prior label!
      const hit = occupied.some((o) => rectsOverlap(box, o, 2))
      if (!hit || (selected && cand === candidates[0])) {
        occupied.push(box)
        const ll = mapInstance.layerPointToLatLng(L.point(cand.x1 + estW / 2, cand.y1 + estH / 2))
        const lblIcon = L.divIcon({
          className: 'lz-typo-icon',
          html: `<span class="lz-map-typo ${selected ? 'is-selected' : ''}">${shortPlaceName(c.label)}<em>${c.total}</em></span>`,
          iconSize: [0, 0],
          iconAnchor: [0, 0],
        })
        const lm = L.marker([ll.lat, ll.lng], {
          icon: lblIcon,
          interactive: true,
          zIndexOffset: selected ? 920 : 540,
        })
        lm.on('click', () => {
          selectedRouteKey.value = ''
          selectedClusterKey.value = c.key
          inspectorSearch.value = ''
        })
        lm.addTo(overlayGroup)
        break
      }
    }
  }
}

function fitVisibleBounds() {
  if (!mapInstance) return
  const list = markerClusters.value
  if (!list.length) {
    mapInstance.setView([32, 42], 2)
    return
  }
  const coords = list.map((c) => projectToBasemap(c.lat, c.lng, basemap.value) as L.LatLngTuple)
  if (coords.length === 1) {
    mapInstance.setView(coords[0], 5)
    return
  }
  const bounds = L.latLngBounds(coords)
  mapInstance.fitBounds(bounds, { padding: [36, 36], maxZoom: 6 })
}

function applyTiles() {
  if (!mapInstance) return
  for (const ly of tileLayers) mapInstance.removeLayer(ly)
  tileErrCount = 0
  tileLayers = buildBasemapLayers(basemap.value, () => {
    tileErrCount += 1
    if (tileErrCount >= 6 && basemap.value !== 'osm') {
      tileWarning.value = '高德底图加载受限，已自动切换国际标准底图'
      setBasemap('osm')
    } else if (tileErrCount >= 8) {
      tileWarning.value = '当前网络底图瓦片加载缓慢，地图符号与文献交互仍可正常使用'
    }
  })
  for (const ly of tileLayers) ly.addTo(mapInstance)
}

function setBasemap(kind: BasemapKind) {
  basemap.value = kind
  applyTiles()
  renderMarkers()
}

function initMap() {
  if (!mapElRef.value || mapInstance) return
  mapInstance = L.map(mapElRef.value, {
    center: [32, 35],
    zoom: 2,
    minZoom: 2,
    maxZoom: 16,
    worldCopyJump: true,
    zoomControl: true,
  })
  routeGroup = L.layerGroup().addTo(mapInstance)
  overlayGroup = L.layerGroup().addTo(mapInstance)
  applyTiles()
  renderMarkers()
  mapInstance.on('zoomend', () => {
    if (mapInstance) {
      mapZoom.value = mapInstance.getZoom()
      renderMarkers()
    }
  })
}

function renderAnnualChart() {
  if (!chartElRef.value) return
  if (!chartInstance) {
    chartInstance = echarts.init(chartElRef.value)
    chartInstance.on('click', (params: any) => {
      const yr = Number(params?.name)
      if (!Number.isNaN(yr)) {
        timelineEnd.value = yr
        if (temporalMode.value === 'interval' && timelineStart.value > yr) {
          timelineStart.value = yr
        }
      }
    })
  }
  const { years, counts } = annualSeriesData.value
  const sStr = String(temporalMode.value === 'cumulative' ? dataMinYear.value : timelineStart.value)
  const eStr = String(timelineEnd.value)

  chartInstance.setOption({
    grid: { top: 22, right: 20, bottom: 24, left: 42 },
    tooltip: {
      trigger: 'axis',
      formatter: (params: any) => {
        const p = Array.isArray(params) ? params[0] : params
        return `${p.name} 年<br/>新增${layer.value === 'publications' ? '独立出版物' : '子故事'}：<b>${p.value}</b>`
      },
    },
    xAxis: {
      type: 'category',
      data: years.map(String),
      axisLabel: { color: '#64748b', fontSize: 10 },
      axisLine: { lineStyle: { color: '#cbd5e1' } },
    },
    yAxis: {
      type: 'value',
      minInterval: 1,
      axisLabel: { color: '#64748b', fontSize: 10 },
      splitLine: { lineStyle: { color: '#f1f5f9' } },
    },
    series: [
      {
        name: '年度出版数量',
        type: 'line',
        data: counts,
        smooth: 0.25,
        symbol: 'circle',
        symbolSize: 5,
        itemStyle: { color: '#2563eb' },
        lineStyle: { width: 2, color: '#2563eb' },
        areaStyle: {
          color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
            { offset: 0, color: 'rgba(37, 99, 235, 0.25)' },
            { offset: 1, color: 'rgba(37, 99, 235, 0.02)' },
          ]),
        },
        markArea: {
          silent: true,
          itemStyle: { color: 'rgba(37, 99, 235, 0.08)' },
          data: [[{ xAxis: sStr }, { xAxis: eStr }]],
        },
        markLine: {
          symbol: 'none',
          lineStyle: { color: '#dc2626', type: 'dashed', width: 1.5 },
          label: { formatter: `${timelineEnd.value}年`, fontSize: 10, color: '#dc2626' },
          data: [{ xAxis: eStr }],
        },
      },
    ],
  })
}

function renderPatternChart() {
  if (!patternChartElRef.value) return
  if (!patternChartInstance) {
    patternChartInstance = echarts.init(patternChartElRef.value)
    patternChartInstance.on('click', (params: any) => {
      const data = patternDiscoveryData.value
      if (data.mode === 'decade_lang') {
        const dObj = params?.data
        if (dObj?.lang && typeof dObj?.decade === 'number') {
          filterLanguage.value = filterLanguage.value === dObj.lang ? '' : dObj.lang
          temporalMode.value = 'interval'
          timelineStart.value = Math.max(dataMinYear.value, dObj.decade)
          timelineEnd.value = Math.min(dataMaxYear.value, dObj.decade + 9)
        }
      } else if (data.mode === 'story_lang') {
        const val = params?.value
        if (Array.isArray(val) && typeof val[1] === 'number') {
          const stName = data.yLabels[val[1]]
          const langName = data.xLabels[val[0]]
          if (stName) {
            layer.value = 'stories'
            selectedStory.value = stName
          }
          if (langName && val[2] > 0) {
            filterLanguage.value = filterLanguage.value === langName ? '' : langName
          }
        }
      }
    })
  }

  const ds = patternDiscoveryData.value
  if (ds.mode === 'decade_lang') {
    patternChartInstance.setOption(
      {
        grid: { top: 14, right: 16, bottom: 26, left: 68 },
        tooltip: {
          trigger: 'item',
          formatter: (p: any) => {
            const d = p.data
            const dtName = DOC_TYPE_MAP[d.domType as LiaozhaiDocType]?.label || ''
            return `<b>${d.lang} · ${d.decade}–${d.decade + 9}年</b><br/>频次：<b>${d.value[2]}</b><br/>主导类型：${dtName}<br/><span style="color:#64748b">点击联动定位地图与时间轴</span>`
          },
        },
        xAxis: {
          type: 'category',
          data: ds.xLabels,
          splitArea: { show: true, areaStyle: { color: ['rgba(248,250,252,0.55)', 'rgba(255,255,255,0.55)'] } },
          axisLabel: { color: '#64748b', fontSize: 10 },
        },
        yAxis: {
          type: 'category',
          data: ds.yLabels,
          axisLabel: { color: '#334155', fontSize: 10, fontWeight: 600 },
        },
        visualMap: undefined,
        series: [
          {
            type: 'scatter',
            data: ds.points.map((pt) => ({
              value: pt.value,
              decade: pt.decade,
              lang: pt.lang,
              domType: pt.domType,
              itemStyle: {
                color: pt.color,
                opacity: 0.86,
                borderColor: '#ffffff',
                borderWidth: 1,
              },
            })),
            symbolSize: (val: any) => {
              const cnt = val?.[2] || 1
              return Math.max(7, Math.min(26, 5 + Math.sqrt(cnt / Math.max(1, ds.maxVal)) * 21))
            },
          },
        ],
      },
      true
    )
  } else {
    patternChartInstance.setOption(
      {
        grid: { top: 14, right: 50, bottom: 26, left: 74 },
        tooltip: {
          trigger: 'item',
          formatter: (p: any) => {
            const val = p.value || [0, 0, 0]
            return `<b>《${ds.yLabels[val[1]]}》 × ${ds.xLabels[val[0]]}</b><br/>收录/出版频次：<b>${val[2]}</b><br/><span style="color:#64748b">点击切换单篇子故事轨迹图</span>`
          },
        },
        xAxis: {
          type: 'category',
          data: ds.xLabels,
          axisLabel: { color: '#475569', fontSize: 10, interval: 0 },
        },
        yAxis: {
          type: 'category',
          data: ds.yLabels,
          axisLabel: { color: '#334155', fontSize: 10, fontWeight: 600 },
        },
        visualMap: {
          min: 0,
          max: ds.maxVal,
          orient: 'vertical',
          right: 4,
          top: 'center',
          itemWidth: 10,
          itemHeight: 90,
          textStyle: { fontSize: 10, color: '#64748b' },
          inRange: {
            color: ['#f8fafc', '#bfdbfe', '#60a5fa', '#2563eb', '#1e3a8a'],
          },
        },
        series: [
          {
            type: 'heatmap',
            data: ds.heatData,
            label: {
              show: true,
              fontSize: 9,
              formatter: (p: any) => (p.value?.[2] > 0 ? String(p.value[2]) : ''),
            },
            itemStyle: {
              borderColor: '#ffffff',
              borderWidth: 1,
            },
          },
        ],
      },
      true
    )
  }
}

async function toggleFullscreen() {
  isFullscreen.value = !isFullscreen.value
  if (!isFullscreen.value) {
    isLandscapeView.value = false
    cleanHud.value = false
  }
  await nextTick()
  mapInstance?.invalidateSize()
  chartInstance?.resize()
  patternChartInstance?.resize()
}

async function toggleLandscapeFullscreen() {
  if (isFullscreen.value && isLandscapeView.value) {
    isFullscreen.value = false
    isLandscapeView.value = false
    cleanHud.value = false
  } else {
    isFullscreen.value = true
    isLandscapeView.value = true
    cleanHud.value = true
  }
  await nextTick()
  setTimeout(() => {
    mapInstance?.invalidateSize()
    chartInstance?.resize()
    patternChartInstance?.resize()
  }, 80)
}

watch([markerClusters, diffusionRoutes, symbolMode, routeMode, basemap, selectedClusterKey, selectedRouteKey], () => {
  renderMarkers()
})

watch([annualSeriesData, temporalMode, timelineStart, timelineEnd], () => {
  renderAnnualChart()
})

watch([patternDiscoveryData, patternChartMode], () => {
  renderPatternChart()
})

watch(
  () => props.dataset,
  async () => {
    await nextTick()
    renderMarkers()
    renderAnnualChart()
    renderPatternChart()
    if (markerClusters.value.length) fitVisibleBounds()
  }
)

onMounted(async () => {
  await nextTick()
  initMap()
  renderAnnualChart()
  renderPatternChart()
  if (typeof ResizeObserver !== 'undefined') {
    resizeObs = new ResizeObserver(() => {
      mapInstance?.invalidateSize()
      chartInstance?.resize()
      patternChartInstance?.resize()
    })
    if (mapElRef.value) resizeObs.observe(mapElRef.value)
    if (chartElRef.value) resizeObs.observe(chartElRef.value)
    if (patternChartElRef.value) resizeObs.observe(patternChartElRef.value)
  }
})

onBeforeUnmount(() => {
  stopPlay()
  resizeObs?.disconnect()
  mapInstance?.remove()
  mapInstance = null
  chartInstance?.dispose()
  chartInstance = null
  patternChartInstance?.dispose()
  patternChartInstance = null
})
</script>

<style scoped>
.lz-card {
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 14px;
  background: var(--surface, #ffffff);
  border: 1px solid var(--border, #e2e8f0);
  border-radius: 14px;
  box-shadow: 0 2px 10px rgba(15, 23, 42, 0.04);
}
.lz-card.is-fullscreen {
  position: fixed;
  inset: 0;
  z-index: 9999;
  border-radius: 0;
  padding: 12px;
  background: #ffffff;
  overflow-y: auto;
}
.lz-card.is-landscape-mobile {
  width: 100vh !important;
  height: 100vw !important;
  transform: rotate(90deg) translateY(-100%);
  transform-origin: top left;
  overflow: hidden;
  padding: 8px;
}

.lz-header {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}
.lz-title-wrap {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}
.lz-badge-icon {
  font-size: 20px;
  line-height: 1;
}
.lz-title-block {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}
.lz-title-row {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.lz-title {
  font-size: 15px;
  color: #0f172a;
}
.lz-source-pill {
  font-size: 11px;
  padding: 2px 8px;
  border-radius: 999px;
  background: #eff6ff;
  color: #1d4ed8;
  font-weight: 600;
}
.lz-source-pill.custom {
  background: #ecfdf5;
  color: #047857;
}

.lz-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
}
.lz-btn {
  padding: 6px 11px;
  border-radius: 8px;
  border: 1px solid #cbd5e1;
  background: #ffffff;
  color: #334155;
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  white-space: nowrap;
}
.lz-btn:hover {
  background: #f8fafc;
}
.lz-btn.active {
  background: #eff6ff;
  color: #1d4ed8;
  border-color: #93c5fd;
}
.lz-btn-primary {
  background: #2563eb;
  color: #ffffff;
  border-color: #2563eb;
}
.lz-btn-primary:hover {
  background: #1d4ed8;
}
.lz-btn-ai {
  background: linear-gradient(135deg, #eef2ff, #eff6ff);
  color: #3730a3;
  border-color: #c7d2fe;
}
.lz-btn-mobile-filter {
  display: none;
}

.lz-basemap-group,
.lz-seg-pill {
  display: inline-flex;
  border: 1px solid #cbd5e1;
  border-radius: 8px;
  overflow: hidden;
  background: #f8fafc;
}
.lz-seg-btn,
.lz-seg-item {
  border: none;
  background: transparent;
  padding: 5px 10px;
  font-size: 12px;
  font-weight: 600;
  color: #475569;
  cursor: pointer;
  white-space: nowrap;
}
.lz-seg-btn.active,
.lz-seg-item.active {
  background: #2563eb;
  color: #ffffff;
}

/* Upload Bar */
.lz-upload-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 10px 12px;
  border-radius: 10px;
  background: #f8fafc;
  border: 1px dashed #94a3b8;
}
.lz-upload-hint {
  font-size: 12px;
  color: #475569;
}
.lz-upload-controls {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}
.lz-radio-pill {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-size: 12px;
  color: #334155;
  cursor: pointer;
}
.lz-file-label {
  display: inline-flex;
  align-items: center;
  justify-content: center;
}
.lz-file-hidden {
  display: none;
}
.lz-upload-status {
  width: 100%;
  font-size: 12px;
  color: #047857;
  font-weight: 600;
}
.lz-upload-status.isErr {
  color: #dc2626;
}

/* Controls Strip */
.lz-controls-strip {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 10px 12px;
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  border-radius: 10px;
}
.lz-control-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
}
.lz-ctrl-block {
  display: flex;
  align-items: center;
  gap: 6px;
}
.lz-ctrl-label {
  font-size: 12px;
  font-weight: 700;
  color: #475569;
  white-space: nowrap;
}
.lz-kpi-strip {
  margin-left: auto;
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.lz-kpi {
  font-size: 12px;
  color: #475569;
  padding: 4px 10px;
  border-radius: 999px;
  background: #ffffff;
  border: 1px solid #e2e8f0;
}
.lz-kpi strong {
  color: #1d4ed8;
}

/* Story Search Bar */
.lz-story-search-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  padding-top: 6px;
  border-top: 1px solid #e2e8f0;
}
.lz-story-input {
  min-width: 220px;
  flex: 1 1 220px;
}
.lz-story-select {
  max-width: 240px;
}
.lz-hot-stories {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
}
.lz-hot-chip {
  padding: 3px 9px;
  border-radius: 999px;
  border: 1px solid #cbd5e1;
  background: #ffffff;
  font-size: 11px;
  color: #334155;
  cursor: pointer;
}
.lz-hot-chip.active {
  background: #2563eb;
  color: #ffffff;
  border-color: #2563eb;
}

/* 6D Filter Matrix */
.lz-filter-matrix {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding-top: 6px;
  border-top: 1px solid #e2e8f0;
}
.lz-doc-types-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}
.lz-doc-pills {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.lz-type-chip {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 4px 10px;
  border-radius: 999px;
  border: 1px solid #cbd5e1;
  background: #ffffff;
  color: #64748b;
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  opacity: 0.6;
}
.lz-type-chip.active {
  opacity: 1;
  background: var(--chip-bg);
  color: var(--chip-color);
  border-color: var(--chip-color);
}
.lz-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
}
.lz-cnt {
  font-size: 11px;
}

.lz-select-grid {
  display: grid;
  grid-template-columns: repeat(6, minmax(0, 1fr));
  gap: 8px;
  align-items: end;
}
.lz-field {
  display: flex;
  flex-direction: column;
  gap: 3px;
}
.lz-field span {
  font-size: 11px;
  font-weight: 600;
  color: #64748b;
}
.lz-field-wide {
  grid-column: span 1;
}
.lz-select,
.lz-input {
  width: 100%;
  box-sizing: border-box;
  padding: 5px 8px;
  border-radius: 7px;
  border: 1px solid #cbd5e1;
  background: #ffffff;
  color: #0f172a;
  font-size: 12px;
}
.lz-filter-reset-wrap {
  display: flex;
  align-items: center;
}

/* Main Stage */
.lz-main-stage {
  display: grid;
  grid-template-columns: 1fr;
  gap: 12px;
}
.lz-main-stage.has-inspector {
  grid-template-columns: minmax(0, 1fr) 390px;
}
.lz-map-pane {
  position: relative;
  border-radius: 12px;
  overflow: hidden;
  border: 1px solid #cbd5e1;
  min-height: 640px;
}
.lz-card.is-fullscreen .lz-map-pane {
  min-height: 68vh;
}
.lz-map-canvas {
  width: 100%;
  height: 640px;
  background: #e2e8f0;
}
.lz-card.is-fullscreen .lz-map-canvas {
  height: 68vh;
}
.lz-tile-warn {
  position: absolute;
  top: 10px;
  left: 50%;
  transform: translateX(-50%);
  z-index: 500;
  background: #fffbeb;
  border: 1px solid #fcd34d;
  color: #92400e;
  padding: 5px 12px;
  border-radius: 8px;
  font-size: 12px;
  display: flex;
  align-items: center;
  gap: 8px;
}
.lz-warn-close {
  border: none;
  background: none;
  font-size: 14px;
  cursor: pointer;
}
.lz-loading-overlay {
  position: absolute;
  inset: 0;
  z-index: 600;
  background: rgba(255, 255, 255, 0.78);
  display: flex;
  align-items: center;
  justify-content: center;
  font-weight: 600;
  color: #1e293b;
}

/* Bibliographic Inspector */
.lz-inspector {
  display: flex;
  flex-direction: column;
  border: 1px solid #cbd5e1;
  border-radius: 12px;
  background: #ffffff;
  height: 640px;
  overflow: hidden;
}
.lz-ins-head {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 8px;
  padding: 12px;
  background: #f8fafc;
  border-bottom: 1px solid #e2e8f0;
}
.lz-ins-title {
  font-size: 14px;
  font-weight: 800;
  color: #0f172a;
}
.lz-ins-count {
  margin-left: 6px;
  font-size: 12px;
  font-weight: 600;
  color: #2563eb;
}
.lz-ins-sub {
  font-size: 11px;
  color: #64748b;
  margin-top: 2px;
}
.lz-ins-close {
  border: none;
  background: #e2e8f0;
  color: #334155;
  width: 24px;
  height: 24px;
  border-radius: 50%;
  cursor: pointer;
}
.lz-ins-dist {
  padding: 8px 12px;
  border-bottom: 1px solid #f1f5f9;
}
.lz-dist-bar {
  display: flex;
  height: 7px;
  border-radius: 999px;
  overflow: hidden;
  background: #f1f5f9;
}
.lz-dist-seg {
  height: 100%;
}
.lz-dist-labels {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 5px;
  font-size: 11px;
  color: #475569;
}
.lz-dist-lbl {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}
.lz-dist-lbl i {
  width: 7px;
  height: 7px;
  border-radius: 50%;
}
.lz-ins-search {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 8px 12px;
  border-bottom: 1px solid #e2e8f0;
}
.lz-ins-list {
  flex: 1;
  overflow-y: auto;
  padding: 10px 12px;
  display: flex;
  flex-direction: column;
  gap: 9px;
}
.lz-bib-card {
  border: 1px solid #e2e8f0;
  border-radius: 9px;
  padding: 9px 10px;
  background: #f8fafc;
  display: flex;
  flex-direction: column;
  gap: 5px;
}
.lz-bib-top {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 5px;
}
.lz-bib-type {
  font-size: 11px;
  font-weight: 700;
  padding: 1px 7px;
  border-radius: 999px;
}
.lz-bib-year {
  font-size: 11px;
  font-weight: 700;
  color: #0f172a;
}
.lz-bib-badge {
  font-size: 10px;
  padding: 1px 6px;
  border-radius: 4px;
  background: #e2e8f0;
  color: #334155;
}
.lz-bib-badge.genre {
  background: #fef3c7;
  color: #92400e;
}
.lz-bib-work,
.lz-bib-story-title {
  font-size: 13px;
  font-weight: 700;
  color: #0f172a;
  line-height: 1.4;
}
.lz-canon-tag {
  margin-left: 6px;
  font-size: 11px;
  font-weight: 600;
  color: #2563eb;
}
.lz-bib-meta {
  display: flex;
  flex-direction: column;
  gap: 2px;
  font-size: 11.5px;
  color: #475569;
  line-height: 1.45;
}
.lz-stories-toggle {
  margin-top: 2px;
  border: 1px solid #cbd5e1;
  background: #ffffff;
  color: #1d4ed8;
  border-radius: 6px;
  padding: 3px 8px;
  font-size: 11px;
  font-weight: 600;
  cursor: pointer;
}
.lz-pub-story-list {
  margin-top: 6px;
  max-height: 170px;
  overflow-y: auto;
  border-left: 2px solid #93c5fd;
  padding-left: 8px;
  display: flex;
  flex-direction: column;
  gap: 3px;
}
.lz-pub-story-item {
  font-size: 11px;
  color: #334155;
}
.lz-st-canon {
  margin-left: 4px;
  color: #64748b;
}

/* Temporal Deck & Chart */
.lz-temporal-deck {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 10px 12px;
  border: 1px solid #e2e8f0;
  border-radius: 12px;
  background: #f8fafc;
}
.lz-timeline-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}
.lz-tl-modes {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
}
.lz-undated-chk {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: 12px;
  color: #475569;
  cursor: pointer;
}
.lz-tl-playback {
  display: flex;
  align-items: center;
  gap: 6px;
}
.lz-tl-inputs {
  display: flex;
  align-items: center;
  gap: 6px;
}
.lz-yr-box {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-size: 12px;
  color: #475569;
}
.lz-yr-box input {
  width: 66px;
  padding: 3px 6px;
  border-radius: 6px;
  border: 1px solid #cbd5e1;
  font-size: 12px;
  text-align: center;
}
.lz-slider-row {
  display: flex;
  align-items: center;
  gap: 10px;
}
.lz-slider-edge {
  font-size: 11px;
  font-weight: 700;
  color: #64748b;
  min-width: 34px;
}
.lz-sliders-wrap {
  flex: 1;
  display: flex;
  gap: 8px;
}
.lz-range {
  width: 100%;
  accent-color: #2563eb;
}
.lz-charts-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
}
.lz-chart-wrap {
  min-width: 0;
  overflow: hidden;
  background: #ffffff;
  border: 1px solid #e2e8f0;
  border-radius: 10px;
  padding: 8px 10px;
}
.lz-chart-head {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: 6px;
  margin-bottom: 4px;
}
.lz-chart-title {
  font-size: 12px;
  font-weight: 700;
  color: #334155;
}
.lz-chart-window {
  font-size: 11px;
  font-weight: 600;
  color: #2563eb;
}
.lz-chart-insight {
  font-size: 11px;
  font-weight: 600;
  color: #7c3aed;
  background: #f5f3ff;
  padding: 2px 7px;
  border-radius: 999px;
}
.lz-chart-canvas {
  width: 100%;
  height: 185px;
}
.lz-route-type-badge {
  display: inline-block;
  padding: 1px 7px;
  border-radius: 999px;
  font-weight: 700;
  margin-right: 6px;
}
.lz-route-scholarly-note {
  font-size: 12px;
  color: #334155;
  line-height: 1.5;
  background: #f8fafc;
  padding: 6px 8px;
  border-radius: 7px;
  border-left: 3px solid #2563eb;
}
.lz-connected-routes {
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.lz-cr-label {
  font-size: 11px;
  font-weight: 700;
  color: #475569;
}
.lz-cr-pills {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
}
.lz-cr-pill {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  border: 1px solid #cbd5e1;
  background: #f8fafc;
  color: #1e293b;
  border-radius: 999px;
  padding: 2px 8px;
  font-size: 11px;
  font-weight: 600;
  cursor: pointer;
}
.lz-cr-pill i {
  width: 7px;
  height: 7px;
  border-radius: 50%;
}
:deep(.lz-flow-arc) {
  animation: lzDashFlow 14s linear infinite;
  cursor: pointer;
}
@keyframes lzDashFlow {
  from {
    stroke-dashoffset: 160;
  }
  to {
    stroke-dashoffset: 0;
  }
}
:deep(.lz-arrow-icon),
:deep(.lz-route-badge-icon) {
  background: transparent;
  border: none;
}
:deep(.lz-arrow-wrap) {
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
}
:deep(.lz-route-tag) {
  display: inline-block;
  padding: 1px 5px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.92);
  border: 1px solid #2563eb;
  font-size: 10px;
  font-weight: 700;
  white-space: nowrap;
  box-shadow: 0 1px 3px rgba(15, 23, 42, 0.14);
  cursor: pointer;
}

/* Global Leaflet divIcon styling inside scoped component via :deep */
:deep(.lz-div-icon) {
  background: transparent;
  border: none;
}
:deep(.lz-sym-wrap) {
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
}
:deep(.lz-pie-svg) {
  filter: drop-shadow(0 1px 3px rgba(15, 23, 42, 0.22));
  transition: transform 0.15s ease;
}
:deep(.lz-sym-wrap:hover .lz-pie-svg),
:deep(.lz-sym-wrap.is-selected .lz-pie-svg) {
  transform: scale(1.12);
}
:deep(.lz-typo-icon) {
  background: transparent;
  border: none;
  pointer-events: auto;
}
:deep(.lz-map-typo) {
  position: relative;
  display: inline-flex;
  align-items: baseline;
  gap: 3px;
  transform: translate(-50%, -50%);
  white-space: nowrap;
  font-size: 11px;
  font-weight: 700;
  color: #1e293b;
  letter-spacing: 0.01em;
  text-shadow:
    -1.2px -1.2px 0 rgba(255, 255, 255, 0.96),
    1.2px -1.2px 0 rgba(255, 255, 255, 0.96),
    -1.2px 1.2px 0 rgba(255, 255, 255, 0.96),
    1.2px 1.2px 0 rgba(255, 255, 255, 0.96),
    0 0 6px rgba(255, 255, 255, 0.98);
  cursor: pointer;
}
:deep(.lz-map-typo em) {
  font-style: normal;
  font-size: 10px;
  font-weight: 800;
  color: #1d4ed8;
}
:deep(.lz-map-typo.is-selected) {
  color: #1d4ed8;
  font-size: 12px;
}
:deep(.lz-badge-anchor) {
  position: relative;
  width: 14px;
  height: 14px;
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
}
:deep(.lz-anchor-pin) {
  border-radius: 50%;
  border: 1.5px solid #ffffff;
  box-shadow: 0 1px 4px rgba(15, 23, 42, 0.35);
}
:deep(.lz-pin-float) {
  position: absolute;
  bottom: 15px;
  left: 50%;
  transform: translateX(-50%);
  width: max-content;
}
:deep(.lz-pin-card) {
  display: flex;
  flex-direction: column;
  width: max-content;
  background: rgba(255, 255, 255, 0.95);
  border: 1px solid #cbd5e1;
  border-radius: 6px;
  overflow: visible;
  box-shadow: 0 2px 6px rgba(15, 23, 42, 0.14);
  cursor: pointer;
  transition: transform 0.15s ease, border-color 0.15s ease;
}
:deep(.lz-badge-anchor:hover .lz-pin-card),
:deep(.lz-badge-anchor.is-selected .lz-pin-card) {
  border-color: #1d4ed8;
  box-shadow: 0 3px 10px rgba(37, 99, 235, 0.28);
}
:deep(.lz-pin-top) {
  display: flex;
  align-items: center;
  gap: 4px;
  padding: 2px 6px;
  white-space: nowrap;
}
:deep(.lz-pin-name) {
  font-size: 11px;
  font-weight: 700;
  color: #0f172a;
}
:deep(.lz-pin-num) {
  font-size: 11px;
  font-weight: 800;
  color: #1d4ed8;
}
:deep(.lz-pin-bar) {
  display: flex;
  height: 3px;
  width: 100%;
  border-radius: 0 0 5px 5px;
  overflow: hidden;
  background: #e2e8f0;
}
:deep(.lz-bar-seg) {
  height: 100%;
}

@media (max-width: 1024px) {
  .lz-charts-grid {
    grid-template-columns: 1fr;
  }
  .lz-select-grid {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
  .lz-main-stage.has-inspector {
    grid-template-columns: 1fr;
  }
  .lz-inspector {
    height: auto;
    max-height: 460px;
  }
}

@media (max-width: 768px) {
  .lz-card {
    padding: 10px;
  }
  .lz-btn-mobile-filter {
    display: inline-flex;
  }
  .lz-controls-strip.mobile-collapsed {
    display: none;
  }
  .lz-select-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .lz-map-pane,
  .lz-map-canvas {
    min-height: 420px;
    height: 420px;
  }
  .lz-kpi-strip {
    margin-left: 0;
  }
}
</style>
