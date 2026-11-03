-- Exportiert Forever-Entitäten aus einer QuestieDB-Kopie als JSONL, ohne Wowhead-Schichten.
-- Aufruf im QuestieDB-Wurzelverzeichnis: lua questiedb_export.lua <out_dir> <commit> [--include-wowhead]

local outDir, commit = arg[1], arg[2]
assert(outDir and commit, "usage: questiedb_export.lua <out_dir> <commit> [--include-wowhead]")
local includeWowhead = arg[3] == "--include-wowhead"
local LOCALE = "deDE"

-- Korrekturen, deren Dateien Wowhead als Quelle ausweisen.
local WOWHEAD_DERIVED = { "^Forever/generated/", "^Forever/legacy/itemStartFixes%.lua$" }

local function isWowheadDerived(file)
  for _, pattern in ipairs(WOWHEAD_DERIVED) do
    if file:match(pattern) then return true end
  end
  return false
end

local config = dofile("src/config.lua")
local flavorLoader = dofile("generator/flavor.lua")
local runtime = dofile("generator/runtime.lua")
local l10nInputs = dofile("generator/l10n-inputs.lua")

local ESCAPES = { ['"'] = '\\"', ["\\"] = "\\\\", ["\n"] = "\\n", ["\r"] = "\\r", ["\t"] = "\\t" }

local function encodeString(value)
  local escaped = value:gsub('[%z\1-\31"\\]', function(char)
    return ESCAPES[char] or ("\\u%04x"):format(char:byte())
  end)
  return '"' .. escaped .. '"'
end

local encode

-- Zonen-IDs sind Schlüssel und dürfen nicht als Array-Positionen enden.
local function encodeMap(map)
  local keys = {}
  for key in pairs(map) do keys[#keys + 1] = key end
  table.sort(keys, function(a, b) return tostring(a) < tostring(b) end)
  local parts = {}
  for _, key in ipairs(keys) do
    parts[#parts + 1] = encodeString(tostring(key)) .. ":" .. encode(map[key])
  end
  return "{" .. table.concat(parts, ",") .. "}"
end

-- Positionsfelder behalten Löcher als null, z.B. startedBy = {nil, {123}}.
local function encodeArray(list)
  local last = 0
  for key in pairs(list) do
    assert(type(key) == "number" and key >= 1 and key % 1 == 0, "unexpected key: " .. tostring(key))
    last = math.max(last, key)
  end
  assert(last <= 10000, "sparse table looks like a map, max key: " .. last)
  local parts = {}
  for index = 1, last do parts[index] = encode(list[index]) end
  return "[" .. table.concat(parts, ",") .. "]"
end

function encode(value)
  local kind = type(value)
  if value == nil then return "null" end
  if kind == "string" then return encodeString(value) end
  if kind == "number" then return ("%.14g"):format(value) end
  if kind == "boolean" then return tostring(value) end
  assert(kind == "table", "unsupported type: " .. kind)
  if type(next(value)) == "string" then return encodeMap(value) end
  return encodeArray(value)
end

local function encodeTriggerEnd(value)
  return "[" .. encode(value[1]) .. "," .. (value[2] and encodeMap(value[2]) or "null") .. "]"
end

local function encodeExtraObjectives(rows)
  local parts = {}
  for index, row in ipairs(rows) do
    local cells = {}
    local last = 0
    for key in pairs(row) do last = math.max(last, key) end
    for cell = 1, last do
      cells[cell] = (cell == 1 and row[cell]) and encodeMap(row[cell]) or encode(row[cell])
    end
    parts[index] = "[" .. table.concat(cells, ",") .. "]"
  end
  return "[" .. table.concat(parts, ",") .. "]"
end

local FIELD_ENCODERS = {
  spawns = encodeMap,
  waypoints = encodeMap,
  triggerEnd = encodeTriggerEnd,
  extraObjectives = encodeExtraObjectives,
}

-- Basis und Traces pro Feld zusammenführen, false löscht einen Eintrag.
local function loadTranslations(flavor, typeName)
  local base, corrections = l10nInputs.load("l10n", flavor, typeName, LOCALE)
  for _, rows in ipairs(corrections) do
    for id, fields in pairs(rows) do
      base[id] = base[id] or {}
      for name, value in pairs(fields) do
        base[id][name] = value or nil
      end
    end
  end
  return base
end

local function renderRow(id, row, meta, translation, isNew)
  local parts = { '"id":' .. id, '"is_new":' .. tostring(isNew) }
  for index = 1, meta.fieldCount do
    local value = row[index]
    if value ~= nil then
      local name = meta.names[index]
      local encoder = FIELD_ENCODERS[name] or encode
      parts[#parts + 1] = encodeString(name) .. ":" .. encoder(value)
    end
  end
  if translation and next(translation) then
    parts[#parts + 1] = '"' .. LOCALE .. '":' .. encodeMap(translation)
  end
  return "{" .. table.concat(parts, ",") .. "}\n"
end

local flavor = config.flavorByName.Forever
local loaded = flavorLoader.load(flavor, nil, false)

local baseIds = {}
for typeName, entry in pairs(loaded) do
  baseIds[typeName] = {}
  for id in pairs(entry.entities) do baseIds[typeName][id] = true end
end

local db = runtime.build()
local applied, excluded = {}, {}
local selected = {}
for _, spec in ipairs(db.CorrectionManifest) do
  if not includeWowhead and isWowheadDerived(spec.file) then
    excluded[#excluded + 1] = spec.file
  else
    selected[#selected + 1] = spec
    if config.correctionApplies(spec, flavor) then applied[#applied + 1] = spec.file end
  end
end
db.CorrectionManifest = selected
runtime.loadCorrections(db, flavor)

local counts = {}
for _, entityType in ipairs(config.entityTypes) do
  local name = entityType.name
  local entry = loaded[name]
  db.Corrections.ApplyStaticToEntities(name, entry.entities, flavor, db.Corrections.OWNER)

  local translations = loadTranslations(flavor, name)
  local path = ("%s/forever_%s.jsonl"):format(outDir, name:lower())
  local file = assert(io.open(path, "wb"))
  local ids = {}
  for id in pairs(entry.entities) do ids[#ids + 1] = id end
  table.sort(ids)

  local stats = { rows = #ids, new = 0, translated = 0, nameless = 0 }
  for _, id in ipairs(ids) do
    local row = entry.entities[id]
    local isNew = not baseIds[name][id]
    if isNew then stats.new = stats.new + 1 end
    if translations[id] and next(translations[id]) then stats.translated = stats.translated + 1 end
    if not row[1] then stats.nameless = stats.nameless + 1 end
    assert(file:write(renderRow(id, row, entry.meta, translations[id], isNew)))
  end
  assert(file:close())
  counts[name] = stats
  print(("%-6s rows=%d new=%d %s=%d nameless=%d"):format(
    name, stats.rows, stats.new, LOCALE, stats.translated, stats.nameless))
end

-- Zonennamen für lesbare Orte, Prototyp-Einträge sind keine Spielzonen.
local zoneNames = {}
for name, id in pairs(db.Enum.zoneIDs) do
  local key = tostring(id)
  local current = zoneNames[key]
  if not name:match("PROTOTYPE") and (not current or name < current) then zoneNames[key] = name end
end
local zoneFile = assert(io.open(outDir .. "/forever_zones.json", "wb"))
assert(zoneFile:write(encodeMap(zoneNames), "\n"))
assert(zoneFile:close())

-- Erfahrung liegt als eigene Supportdatei vor, aus Era übernommen und nicht für Forever bestätigt.
local xpModule = {}
local xpEnv = setmetatable({
  QuestieLoader = { ImportModule = function() return xpModule end },
}, { __index = _G })
local xpChunk = assert(loadfile("support/Forever/QuestXP/xpDB-classic.lua"))
setfenv(xpChunk, xpEnv)
xpChunk()
local questXp = {}
for id, row in pairs(xpModule.db) do questXp[tostring(id)] = row[2] end

local factionNames = {}
for name, id in pairs(db.Enum.factionIDs) do
  local key = tostring(id)
  if not factionNames[key] or name < factionNames[key] then factionNames[key] = name end
end
local supportFile = assert(io.open(outDir .. "/forever_support.json", "wb"))
assert(supportFile:write(encodeMap({ quest_xp = questXp, factions = factionNames }), "\n"))
assert(supportFile:close())

local manifest = assert(io.open(outDir .. "/manifest.json", "wb"))
assert(manifest:write(encodeMap({
  source_commit = commit,
  include_wowhead = includeWowhead,
  locale = LOCALE,
  excluded_corrections = excluded,
  applied_corrections = applied,
  counts = counts,
}), "\n"))
assert(manifest:close())
print("excluded: " .. table.concat(excluded, ", "))
