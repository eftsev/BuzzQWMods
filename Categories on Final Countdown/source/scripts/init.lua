-- Before Final Countdown every player picks one category out of four on the
-- game's own category screen. The round then plays only the picked categories:
-- one question of each before a second one of any.
local QUESTIONS = 60
local OFFER = 4
local DISC = 'PACK0100'
local SPARE = 8 -- extra categories, so that those of earlier rounds can be left out
-- Questions a category needs to be offered, by number of players: together the
-- picks always cover the 60 questions.
local MINIMUM = {[2] = 30, [3] = 20, [4] = 15, [5] = 12, [6] = 10, [7] = 9, [8] = 8}

-- The game can load this script more than once into the same Lua state.
FinalCountdownCategories = FinalCountdownCategories or {
    categories = {}, -- id -> {id, name, key, parent, questions}
    finals = {},     -- game -> categories it can use in Final Countdown
}
local shared = FinalCountdownCategories
local categories, finals = shared.categories, shared.finals
local picking = false -- the offer on screen: list of four categories
local order = {}      -- question number of the finale -> index in the picks
local drawn = 0       -- questions drawn in the finale

local function lower(text) return string.lower(tostring(text)) end
local function yes(value) return value == true or value == 1 end
local function random(n) return n > 1 and GetRandomisedIntegerRangedNoZero(n) or 1 end
local function shuffle(list)
    for i = #list, 2, -1 do
        local j = random(i)
        list[i], list[j] = list[j], list[i]
    end
    return list
end

-- Memory ---------------------------------------------------------------------
-- Every round, and the menu after a game, runs in a Lua state of its own. What
-- the mod has to remember sits in a text of the engine that no script of the
-- game uses: "FCC;stage;game;pool;picks;games;catalog".
--   stage    new (nothing prepared), ready, or over (the finale was played)
--   pool     categories that can be offered, picks the chosen ones
--   games    names of the games that belong to a pack
--   catalog  categories with enough questions and the numbers of their games;
--            0 is a category of the disc
local function writeItems(items)
    local parts = {}
    for _, item in ipairs(items) do
        table.insert(parts, string.format('%d,%s,%s,%s,', item.id, item.key, item.file, item.pack))
    end
    return table.concat(parts)
end
local function readItems(text)
    local items = {}
    for id, key, file, pack in string.gmatch(text, '(%d+),([^,;]+),([^,;]+),([^,;]+),') do
        table.insert(items, {id = tonumber(id), key = key, file = file, pack = pack})
    end
    return items
end
local function recall()
    if not shared.memory then
        local _, _, stage, name, pool, picks, games, catalog =
            string.find(tostring(GetCurrentThemeTextureName()), '^FCC;(%a+);([^;]*);([^;]*);([^;]*);([^;]*);([^;]*)$')
        shared.memory = {stage = stage or 'new', game = name or '', pool = readItems(pool or ''), picks = readItems(picks or ''),
                  games = games or '', catalog = catalog or ''}
    end
    return shared.memory
end
local function remember()
    SetCurrentThemeTextureName(table.concat({'FCC', shared.memory.stage, shared.memory.game, writeItems(shared.memory.pool),
                                             writeItems(shared.memory.picks), shared.memory.games, shared.memory.catalog}, ';'))
end
local function forgetGame()
    recall()
    shared.memory.stage, shared.memory.pool, shared.memory.picks = 'new', {}, {}
end

-- The game registers its categories only once, before the first menu.
local function saveCatalog()
    if not next(categories) then return end
    local byName, parents, items, list, names = {}, {}, {}, {}, {}
    for _, category in pairs(categories) do
        byName[category.name] = category
        parents[category.parent] = true
    end
    local function add(category, file, pack, number)
        if parents[category.id] or category.questions < MINIMUM[8] then return end
        local item = items[category.id]
        if not item then
            item = {text = string.format('%d,%s,%s,%s,%d,', category.id, category.key, file, pack, category.questions), games = {}}
            items[category.id] = item
            table.insert(list, item)
        end
        if item.games[#item.games] ~= number then table.insert(item.games, number) end
    end
    for name, rows in pairs(finals) do
        local number = #names + 1
        for _, row in ipairs(rows) do
            local category = byName[row.name]
            if category then
                if not parents[category.id] and category.questions >= MINIMUM[8] then names[number] = name end
                add(category, row.file, row.pack, number)
            end
        end
    end
    -- The disc keeps the questions of a main category in one file named after it.
    for _, category in pairs(categories) do
        local main = categories[category.parent]
        if category.disc and main then add(category, 'q_' .. (string.gsub(main.name, ' ', '')), DISC, 0) end
    end
    local parts = {}
    for _, item in ipairs(list) do table.insert(parts, item.text .. ' ' .. table.concat(item.games, ' ') .. ' ,') end
    recall()
    shared.memory.games, shared.memory.catalog = table.concat(names, ',') .. ',', table.concat(parts)
    remember()
    Buzz.log('catalog/' .. #names .. '/' .. #list .. '/' .. string.len(shared.memory.catalog))
end

-- Offering -------------------------------------------------------------------
local function players()
    local list = {}
    for c = 1, GetNumberOfContestantsCurrentlyPlayingIncludingLeftPlayers() do
        if not yes(HasContestantLeftGame(c)) then table.insert(list, c) end
    end
    return list
end

-- At the start of a game: categories with enough questions, in random order.
-- The game of a pack uses its own categories. Every other game uses those of all
-- installed packs, and the disc's as well when the packs do not have enough.
local function preparePool()
    local count, number, n = #players(), nil, 0
    local minimum, pool, disc = MINIMUM[count], {}, {}
    for name in string.gmatch(recall().games, '([^,]+),') do
        n = n + 1
        if name == shared.memory.game then number = ' ' .. n .. ' ' end
    end
    if minimum then
        for id, key, file, pack, questions, games in string.gmatch(shared.memory.catalog, '(%d+),([^,]+),([^,]+),([^,]+),(%d+),([^,]+),') do
            if tonumber(questions) >= minimum and (not number or string.find(games, number, 1, true)) then
                table.insert(pack == DISC and disc or pool, {id = tonumber(id), key = key, file = file, pack = pack})
            end
        end
        if #pool < count * OFFER then
            for _, item in ipairs(disc) do table.insert(pool, item) end
        end
    end
    Buzz.log('pool/' .. count .. '/' .. tostring(minimum) .. '/' .. #pool .. '/' .. shared.memory.game)
    shuffle(pool)
    while #pool > count * OFFER + SPARE do table.remove(pool) end
    shared.memory.stage, shared.memory.pool, shared.memory.picks = 'ready', pool, {}
    remember()
end

-- A category that is played before the finale makes room for another one.
local function dropPlayed(key, file)
    local pool = recall().pool
    if shared.memory.stage ~= 'ready' or #shared.memory.picks > 0 or #pool <= #players() * OFFER then return end
    for i, item in ipairs(pool) do
        if lower(item.key) == lower(key) or item.pack ~= DISC and lower(item.file) == lower(file) then
            table.remove(pool, i)
            Buzz.log('dropped/' .. item.key)
            return remember()
        end
    end
end

local function letPlayersPick()
    local list, pool = players(), recall().pool
    if #list < 2 or #pool < #list * OFFER then return false end
    local result, answer = {}, nil
    local choice = RoundChoice
    local pick, table4 = choice.PickNextRound, choice.CreateNextRoundTableForLocalGame
    choice.CreateNextRoundTableForLocalGame = function()
        local names = {}
        for i, item in ipairs(picking) do names[i] = Text.GetTextFromNamedString(item.key) end
        return names
    end
    choice.PickNextRound = function(...)
        answer = pick(...)
        return answer
    end
    -- After a pick Buzz announces the next round. Once, after the last pick, is enough.
    local quiet, last = false, false
    local announce, open, start = GetNextRoundTransitionSpeechId, OpenFixedSpeech, StartSpeechWhenLoaded
    GetNextRoundTransitionSpeechId = function(...)
        quiet = not last
        return announce(...)
    end
    OpenFixedSpeech = function(...)
        if not quiet then return open(...) end
    end
    StartSpeechWhenLoaded = function(...)
        if not quiet then return start(...) end
    end
    local ours = {GetNextRoundTransitionSpeechId, OpenFixedSpeech, StartSpeechWhenLoaded}
    shared.stopPicking = function()
        shared.stopPicking = nil
        picking = false
        -- After a game the engine has already put its own functions back.
        if GetNextRoundTransitionSpeechId == ours[1] then GetNextRoundTransitionSpeechId = announce end
        if OpenFixedSpeech == ours[2] then OpenFixedSpeech = open end
        if StartSpeechWhenLoaded == ours[3] then StartSpeechWhenLoaded = start end
        choice.PickNextRound, choice.CreateNextRoundTableForLocalGame = pick, table4
    end
    for n, contestant in ipairs(list) do
        picking = {}
        for i = 1, OFFER do picking[i] = pool[(n - 1) * OFFER + i] end
        answer = nil
        Buzz.log('offer/' .. contestant .. '/' .. picking[1].key .. '/' .. picking[2].key .. '/' .. picking[3].key .. '/' .. picking[4].key)
        quiet, last = false, n == #list
        choice.AllowContestantXToPickNextRound(contestant, nil, nil, n == #list)
        local item = picking[answer or 0] or picking[random(OFFER)]
        Buzz.log('picked/' .. contestant .. '/' .. tostring(answer) .. '/' .. item.key)
        table.insert(result, item)
    end
    shared.stopPicking()
    shared.memory.picks = result
    remember()
    return true
end

-- Playing --------------------------------------------------------------------
-- Which pick question n comes from. Each lap has every pick once, in a new order,
-- and never starts with the category that ended the lap before.
local function pickFor(n, picks)
    while #order < n do
        local lap = {}
        for i = 1, #picks do lap[i] = i end
        shuffle(lap)
        if #lap > 1 and lap[1] == order[#order] then lap[1], lap[#lap] = lap[#lap], lap[1] end
        for _, i in ipairs(lap) do table.insert(order, i) end
    end
    return picks[order[n]]
end

local function picksOf(stage)
    if recall().stage == stage and #shared.memory.picks > 0 then return shared.memory.picks end
end
local function finalePicks()
    if lower(GetCurrentRoundName()) == 'finalcountdown' then return picksOf('ready') end
end

local function files(picks)
    local list, seen = {}, {}
    for _, item in ipairs(picks) do
        if not seen[item.file] then
            seen[item.file] = true
            table.insert(list, item)
        end
    end
    return list
end

-- Draws question n with the engine's own function. The engine goes to the next
-- file at every draw and finds nothing when the category is in another one, so
-- draw until it is the turn of the right file.
local function drawFor(n, draw, ...)
    local picks = finalePicks()
    if not picks then return draw(...) end
    if n == 1 then
        SetNumberOfRoundIterations(QUESTIONS)
        drawn, order = 0, {}
    end
    local item, list = pickFor(n, picks), files(picks)
    SetRoundPlanQuestionCategory(item.id)
    for _ = 1, #list do
        local file = list[drawn % #list + 1]
        drawn = drawn + 1
        if file.file == item.file then break end
        draw(...)
    end
    Buzz.log('question/' .. n .. '/' .. item.key .. '/' .. drawn)
    return draw(...)
end

local function wrapNatives()
    -- After a game the engine puts its own functions back, so look at the function.
    if shared.wrapper and GetNumberOfRoundChoicesAvailable == shared.wrapper then return end
    local choices, select = GetNumberOfRoundChoicesAvailable, SelectNextRound
    SelectNextRound = function(...)
        if picking then return end
        if type(GetSubjectNamedTextForChoice) == 'function' and type((...)) == 'number' then
            dropPlayed(GetSubjectNamedTextForChoice((...)))
        end
        return select(...)
    end
    -- The game asks this right before it lets somebody choose the next round.
    GetNumberOfRoundChoicesAvailable = function()
        if picking then return OFFER end
        local count = choices()
        if yes(AmDoingSofaVsSofaGame()) or yes(AmDoingSingleplayerGame()) or not RoundChoice then return count end
        if recall().stage ~= 'ready' then preparePool() end
        -- By now the engine has moved on: the last round is the one to come.
        -- After a game that somebody quit it does not know its last round any more, but
        -- the finale is never a choice of several.
        if #shared.memory.picks == 0 and (count == 1 or count > 0 and yes(IsLastRoundInGame())) then
            select(1) -- the name of the next round is only known once it is selected
            Buzz.log('last/' .. tostring(GetNextRoundName()) .. '/' .. count)
            if lower(GetNextRoundName()) == 'finalcountdown' and letPlayersPick() then
                return 1 -- nothing left for the game itself to ask
            end
        end
        return count
    end
    shared.wrapper = GetNumberOfRoundChoicesAvailable

    -- The question files that are loaded for a round, and unloaded after it.
    local nextCount, nextInfo = GetNextRoundPackageCount, GetNextRoundPackageInfo
    GetNextRoundPackageCount = function()
        local picks = picksOf('ready')
        if picks then return #files(picks) end
        return nextCount()
    end
    GetNextRoundPackageInfo = function(i)
        local picks = picksOf('ready')
        if picks then
            local item = files(picks)[i]
            return item.file, item.pack
        end
        local file, pack = nextInfo(i)
        dropPlayed(nil, file)
        return file, pack
    end
    local currentCount, currentInfo = GetCurrentRoundPackageCount, GetCurrentRoundPackageInfo
    GetCurrentRoundPackageCount = function()
        local picks = finalePicks()
        if picks then return #files(picks) end
        return currentCount()
    end
    GetCurrentRoundPackageInfo = function(i)
        local picks = finalePicks()
        if picks then
            local list = files(picks)
            local item = list[i]
            Buzz.log('unload/' .. item.file)
            if i == #list then -- the finale is over: "play again" starts afresh
                shared.memory.stage = 'over'
                remember()
            end
            return item.file, item.pack
        end
        return currentInfo(i)
    end

    local current, following = SetQuestionIntoCacheForCurrentIteration, SetQuestionIntoCacheForNextIteration
    SetQuestionIntoCacheForCurrentIteration = function(...)
        return drawFor(GetRoundIterationNumber(), current, ...)
    end
    SetQuestionIntoCacheForNextIteration = function(...)
        return drawFor(GetRoundIterationNumber() + 1, following, ...)
    end
end

-- The game registers its categories and rounds after this. Nothing in it tells
-- the number of questions later, so note it as it goes by.
Buzz.on('frontend.boot', function()
    if shared.registers then return end
    shared.registers = true
    local addCategory, clear, addRound = AddQuestionCategoryItem, ClearAllQuestionCategoryItems, AddRoundNew
    AddQuestionCategoryItem = function(id, name, key, parent, media, text, pack, ...)
        if type(id) == 'number' and type(key) == 'string' then
            categories[id] = {id = id, name = lower(name), key = key, parent = tonumber(parent) or 0,
                              questions = (tonumber(media) or 0) + (tonumber(text) or 0), disc = tonumber(pack) == 100}
        end
        return addCategory(id, name, key, parent, media, text, pack, ...)
    end
    ClearAllQuestionCategoryItems = function(...)
        for id in pairs(categories) do categories[id] = nil end
        return clear(...)
    end
    AddRoundNew = function(id, owner, channel, kind, category, pack, file, ...)
        if kind == 'FinalCountdown' and type(file) == 'string' then
            local list = finals[lower(owner)] or {}
            finals[lower(owner)] = list
            table.insert(list, {name = lower(category), pack = pack, file = file})
        end
        return addRound(id, owner, channel, kind, category, pack, file, ...)
    end
    wrapNatives()
end)

Buzz.on('frontend.menu', function()
    wrapNatives()
    if not Tickets or Tickets.finalCountdownCategories then return end
    Tickets.finalCountdownCategories = true
    saveCatalog()
    local create = Tickets.CreateGameStartTicket
    Tickets.CreateGameStartTicket = function(plan, name, ...)
        -- Somebody may have quit while choosing. Not in the menu event: a pause sends that too.
        if shared.stopPicking then shared.stopPicking() end
        saveCatalog()
        forgetGame() -- nothing is left of an earlier game
        shared.memory.game = lower(name)
        remember()
        Buzz.log('game/' .. tostring(plan) .. '/' .. shared.memory.game .. '/' .. string.len(shared.memory.catalog))
        return create(plan, name, ...)
    end
end)
