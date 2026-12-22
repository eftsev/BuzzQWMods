-- RoundFix: every round of the game can be played in a custom pack, in the pack's own order,
-- with the settings Question Studio gives each round.
-- Buzz Mod Manager installs this as Global/SCRIPTS/buzzroundfix.clu (Lua source; the game's
-- IncludeScript compiles source as well as bytecode).
--
-- 1. Pack Game launches every pack with GAMEPLAN_PACK_4P/8P. PACK_4P is Point Builder: four
--    rounds drawn from Eliminator/Boiling Point/Pie Fight/Fastest Finger/Pass The Bomb/Point
--    Stealer/Trigger Finger, then the final. That ignores a custom pack's own round list
--    (AddGamePlanRounds), and a round type the pack did not register falls back to its first
--    round (Point Builder). The pack's p<N>PackGame* launch uses GAMEPLAN_DEFAULT instead, which
--    plays the pack's own AddGamePlanRounds list, as the Classic game does for ChannelHopperGame4p.
--    (Hook: Menu.Callbacks.SetGameLaunch, after NAVISLIDERMENU/menu_callbacks.clu.)
-- 2. roundtypes.clu registers each round with AddRoundType (20 arguments); argument 16 is the
--    minimum number of players, so some rounds are skipped in smaller games. The game's own
--    custom game plan (GAMEPLAN_CUSTOM) lowers every round to 2 with
--    SetRoundMinimumPlayersOverride(2); the same limit applies everywhere, so 2-player games
--    keep those rounds. Argument 17 marks a text-only round (Pass The Bomb, Pie Fight, Final
--    Countdown, Eliminator, On The Spot, Boiling Point); it is cleared so that a pack may give
--    those rounds pictures, music or video. (Hook: AddRoundType, after roundthemenames.clu, which
--    roundtypes.clu includes right before it registers the rounds.)
-- 3. Round settings. Question Studio (mod round-fix) writes Generated/RoundFix into the pack:
--    BuzzRoundFix_<game> = "Type=flags,Type=flags,..." for the pack's 2-4 and 5-8 player games,
--    every round in order. Flags: 1 text, 2 pictures, 4 music, 8 video, 16 gradual answers.
--    A round whose settings differ from the game's own:
--    - question kinds: when the round loads its question plan (GetRoundQuestionPlanScriptName,
--      then IncludeScript of that plan), a plan is stored instead that prefers only the allowed
--      resource types, in the preference orders of RoundPlanPreferAssets, looping;
--    - gradual answers on: AnswerBarSupport.PresentAnswers(10, 'RevealText') as Pie Fight does,
--      and any text still typing is completed before the answers are judged or withdrawn
--      (PauseAnswersTeletype + FinishAnswersTeletype); off: the reveal shows the answers at once.
--      (Hook: AnswerBarSupport, after answerbarsupport.clu, which rebuilds it on every include.)
--    The six text-only rounds always get the stored plan (text only, unless the pack allows more),
--    since their own plans take any question once the text-only flag is cleared.
--    Otherwise packs without Generated/RoundFix, and rounds left at the game's own settings, are unchanged.
--
-- Same approach as the VOICE build's port policies (frontend_policy.cpp: pack_gameplan_policy,
-- round_types_policy, answer_reveal_policy). A Lua error ends the game, so every global is
-- type-checked; when something is missing the game is left unchanged.
if type(BuzzRoundFix) == 'table' then return end
local M = {}
BuzzRoundFix = M

local TEXT, PICTURE, MUSIC, VIDEO, GRADUAL = 1, 2, 4, 8, 16
local KINDS = TEXT + PICTURE + MUSIC + VIDEO
-- The game's own settings (roundtypes.clu), by AddRoundType argument 2, lowercased.
local textOnly = {passthebomb = true, piefight = true, finalcountdown = true, eliminator = true,
                  onthespot = true, boilingpoint = true}
local gradualRounds = {piefight = true, eliminator = true}

local function has(flags, flag) return ((flags - flags % flag) / flag) % 2 == 1 end
local function lower(name)
    if type(name) ~= 'string' then return '' end
    return string.lower(name)
end
local function defaults(round)
    return (textOnly[round] and TEXT or KINDS) + (gradualRounds[round] and GRADUAL or 0)
end
local function currentRound()
    if type(GetCurrentRoundName) ~= 'function' then return '' end
    return lower(GetCurrentRoundName())
end

-- The pack game being played (from its launch), and its rounds' settings.
M.parsed = {}
local function rounds(game)
    if type(game) ~= 'string' or type(_G) ~= 'table' then return nil end
    local data = _G['BuzzRoundFix_' .. game]
    if type(data) ~= 'string' then data = M.namedSettings(game) end
    if type(data) ~= 'string' then return nil end
    local cached = M.parsed[game]
    if cached and cached.data == data then return cached.list end
    local list, from = {}, 1
    while from <= string.len(data) do
        local stop = string.find(data, ',', from, true) or (string.len(data) + 1)
        local item = string.sub(data, from, stop - 1)
        local eq = string.find(item, '=', 1, true)
        if eq then
            local flags = tonumber(string.sub(item, eq + 1))
            if flags then table.insert(list, {type = lower(string.sub(item, 1, eq - 1)), flags = flags}) end
        end
        from = stop + 1
    end
    M.parsed[game] = {data = data, list = list}
    return list
end
-- Diagnostics (M.debug): one line per round and per decision, through the game's own debug
-- outputs (LogStringToFile to BuzzRoundFix_<state>.txt, PrintDebugMessage, print), each in pcall
-- so a missing or failing output never stops the game.
M.debug = false
M.id = string.gsub(tostring(M), '^table: ', '')
local logName, logReady = 'BuzzRoundFix_' .. string.gsub(M.id, '[^%w]', '') .. '.txt', false
local function note(...)
    if not M.debug then return end
    local parts = {}
    for i = 1, select('#', ...) do parts[i] = tostring((select(i, ...))) end
    local line = 'RoundFix[' .. M.id .. '] ' .. table.concat(parts, ' ')
    if type(LogStringToFile) == 'function' then
        if not logReady and type(CreateOrClearLogFile) == 'function' then pcall(CreateOrClearLogFile, logName) end
        logReady = true
        pcall(LogStringToFile, logName, line .. '\n')
        if type(FlushLogFile) == 'function' then pcall(FlushLogFile, logName) end
    end
    if type(PrintDebugMessage) == 'function' then pcall(PrintDebugMessage, line) end
    if type(print) == 'function' then pcall(print, line) end
end
M.note = note
local function call(name)
    local fn = _G and _G[name]
    if type(fn) ~= 'function' then return nil end
    local ok, value = pcall(fn)
    if ok then return value end
    return nil
end

-- The entry of a list for the round being played: by position (0- or 1-based), else by type.
local function entryFor(list, round, index, byPositionOnly)
    if type(index) == 'number' then
        for _, at in ipairs({index + 1, index}) do
            if list[at] and list[at].type == round then return list[at] end
        end
    end
    if byPositionOnly then return nil end
    for _, entry in ipairs(list) do
        if entry.type == round then return entry end
    end
    return nil
end

-- The game runs each scene (menus, quiz) in its own Lua state. Only the menus include the pack's
-- scripts, so in the quiz neither the launch (M.game) nor the BuzzRoundFix_<game> globals exist.
-- Question Studio (1.3 builds) also writes each game's settings as a named text with the same key,
-- and the game's text table is engine-side: every scene can read it.
function M.namedSettings(game)
    if type(Text) ~= 'table' or type(Text.GetTextFromNamedString) ~= 'function' then return nil end
    local ok, value = pcall(Text.GetTextFromNamedString, 'BuzzRoundFix_' .. game)
    -- A missing key gives no text or a placeholder: only "Type=flags,..." counts.
    if ok and type(value) == 'string' and string.find(value, '^%a+=%d+') then return value end
    return nil
end
-- The pack being played, from the round's question files: the pack builder names them p<N>_<name>.
local function packNumber()
    if type(_G) ~= 'table' then return nil end
    for _, pair in ipairs({{'GetCurrentRoundPackageCount', 'GetCurrentRoundPackageInfo'},
                           {'GetNextRoundPackageCount', 'GetNextRoundPackageInfo'}}) do
        local count, info = _G[pair[1]], _G[pair[2]]
        if type(count) == 'function' and type(info) == 'function' then
            local ok, n = pcall(count)
            if ok and type(n) == 'number' then
                for i = 1, n do
                    local got = {pcall(info, i)}
                    if got[1] then
                        for j = 2, table.getn(got) do
                            local number = type(got[j]) == 'string' and string.match(got[j], '^[pP](%d+)_')
                            if number then return tonumber(number), got[j] end
                        end
                    end
                end
            end
        end
    end
    return nil
end
local function packGame()
    local number, file = packNumber()
    if not number then
        if M.lastPack ~= 'none' then M.lastPack = 'none'; note('pack', 'no p<N>_ round file found') end
        return nil
    end
    local eightOn = call('AmDoing8PlayerGame')
    local game = 'p' .. number .. 'PackGame' .. ((eightOn == true or eightOn == 1) and '8p' or '4p')
    if M.lastPack ~= game then
        M.lastPack = game
        note('pack', 'file=' .. tostring(file), 'game=' .. game, 'named=' .. tostring(M.namedSettings(game)))
    end
    return game
end

-- Without the launch (the quiz may run with other globals than the menus), find the pack game
-- from the settings globals: the 2-4 or 5-8 player list whose round at this position is the one
-- being played; with several, the one as long as the game.
local function guessGame(round, index)
    if type(_G) ~= 'table' then return nil end
    local eightOn = call('AmDoing8PlayerGame')
    local suffix = (eightOn == true or eightOn == 1) and '8p' or '4p'
    local count = call('GetNumberOfRoundsInCurrentGame')
    local matches, names = {}, {}
    for key, value in pairs(_G) do
        if type(key) == 'string' and type(value) == 'string' then
            local game = string.match(key, '^BuzzRoundFix_(p%d+PackGame%w+)$')
            if game then
                table.insert(names, game)
                local list = string.sub(game, -2) == suffix and rounds(game)
                if list and entryFor(list, round, index, true) then table.insert(matches, game) end
            end
        end
    end
    if table.getn(matches) > 1 and type(count) == 'number' then
        local same = {}
        for _, game in ipairs(matches) do
            if table.getn(rounds(game)) == count then table.insert(same, game) end
        end
        if table.getn(same) >= 1 then matches = same end
    end
    local summary = table.concat({round, tostring(index), tostring(count), suffix, table.concat(names, '/'),
                                  table.concat(matches, '/')}, ' ')
    if summary ~= M.lastGuess then
        M.lastGuess = summary
        note('guess', 'round=' .. round, 'index=' .. tostring(index), 'count=' .. tostring(count), 'players=' .. suffix,
             'globals=' .. table.concat(names, '/'), 'matches=' .. table.concat(matches, '/'))
    end
    if table.getn(matches) == 1 then return matches[1] end
    return nil
end

-- Last resort, when the round's files are not known yet: the pack games whose named settings
-- exist (pack numbers 101-999, read once per Lua state), and of those the one whose round at this
-- position is the one being played.
function M.guessNamed(round, index)
    local eightOn = call('AmDoing8PlayerGame')
    local suffix = (eightOn == true or eightOn == 1) and '8p' or '4p'
    M.namedGames = M.namedGames or {}
    if not M.namedGames[suffix] then
        local found = {}
        for number = 101, 999 do
            local game = 'p' .. number .. 'PackGame' .. suffix
            if M.namedSettings(game) then table.insert(found, game) end
        end
        M.namedGames[suffix] = found
        note('named', suffix, 'games=' .. table.concat(found, '/'))
    end
    local matches = {}
    for _, game in ipairs(M.namedGames[suffix]) do
        local list = rounds(game)
        if list and entryFor(list, round, index, true) then table.insert(matches, game) end
    end
    if table.getn(matches) == 1 then return matches[1] end
    return nil
end

-- The current round's settings from the pack, or nil (then the game's own settings apply).
local lastNote
local function packSettings(round)
    if round == '' then return nil end
    local index = call('GetCurrentRoundInGame')
    local game, list = M.game, rounds(M.game)
    if not list then
        game = call('GetCurrentGamePlanName')
        list = rounds(game)
    end
    if not list then
        game = packGame()
        list = rounds(game)
    end
    if not list then
        game = guessGame(round, index)
        list = rounds(game)
    end
    if not list then
        game = M.guessNamed(round, index)
        list = rounds(game)
    end
    local entry = list and entryFor(list, round, index, false)
    local flags = entry and entry.flags or nil
    local summary = table.concat({round, tostring(index), tostring(M.game), tostring(game), tostring(flags)}, ' ')
    if summary ~= lastNote then
        lastNote = summary
        note('settings', 'round=' .. round, 'index=' .. tostring(index), 'launch=' .. tostring(M.game),
             'game=' .. tostring(game), 'plan=' .. tostring(call('GetCurrentGamePlanName')), 'flags=' .. tostring(flags))
    end
    return flags
end
M.currentSettings = function()
    local round = currentRound()
    local flags = packSettings(round)
    return flags, round
end

local function installPackGamePlan()
    if type(Menu) ~= 'table' or type(Menu.Callbacks) ~= 'table' then return end
    local callbacks = Menu.Callbacks
    local launch = callbacks.SetGameLaunch
    -- Already ours, or the menu callbacks were loaded again (then wrap the new one).
    if type(launch) ~= 'function' or launch == M.launch then return end
    M.launch = function(context, params, flag)
        -- Only a launch that names a game replaces the remembered one.
        if type(params) == 'table' and type(params[2]) == 'string' then M.game = nil end
        if type(params) == 'table' and type(params[2]) == 'string' and string.find(params[2], '^p%d+PackGame') then
            M.game = params[2]
            if params[1] == 'GAMEPLAN_PACK_4P' or params[1] == 'GAMEPLAN_PACK_8P' then
                params = {'GAMEPLAN_DEFAULT', params[2], params[3]}
            end
        end
        note('launch', type(params) == 'table' and tostring(params[1]) .. ' ' .. tostring(params[2]) or tostring(params),
             'game=' .. tostring(M.game))
        return launch(context, params, flag)
    end
    callbacks.SetGameLaunch = M.launch
end

local function installRoundTypes()
    local addRoundType = AddRoundType
    if type(addRoundType) ~= 'function' or addRoundType == M.addRoundType then return end
    M.addRoundType = function(a1, roundName, a3, a4, a5, questionPlan, a7, a8, a9, a10,
                              a11, a12, a13, a14, a15, minPlayers, textFlag, a18, a19, a20, ...)
        if type(minPlayers) == 'number' and minPlayers > 2 then minPlayers = 2 end
        if textOnly[lower(roundName)] and textFlag == 1 then textFlag = 0 end
        return addRoundType(a1, roundName, a3, a4, a5, questionPlan, a7, a8, a9, a10,
                            a11, a12, a13, a14, a15, minPlayers, textFlag, a18, a19, a20, ...)
    end
    AddRoundType = M.addRoundType
end

-- Resource types: 0 text, 1 music, 2 video, 3 picture (RoundPlanPreferAssets order).
local preferences = {
    {2, 3, 0, 1}, {3, 1, 2, 0}, {3, 0, 2, 1}, {0, 2, 3, 1},
    {3, 2, 1, 0}, {1, 3, 0, 2}, {0, 3, 2, 1}, {3, 0, 2, 1},
}
local resourceFlag = {[0] = TEXT, [1] = MUSIC, [2] = VIDEO, [3] = PICTURE}
local function storePlan(flags)
    CreateRoundQuestionPlan()
    for i, order in ipairs(preferences) do
        local step = i - 1
        AddRoundQuestionPlanOrder(step, 'QUORDER_CLEARPREFERREDRESOURCETYPE', 0, 0)
        for _, resourceType in ipairs(order) do
            if has(flags, resourceFlag[resourceType]) then
                AddRoundQuestionPlanOrder(step, 'QUORDER_ADDPREFERREDRESOURCETYPE', resourceType, 0)
            end
        end
        AddRoundQuestionPlanOrder(step, 'QUORDER_QUESTIONBYPREFERREDRESOURCETYPE', 0, 0)
    end
    AddRoundQuestionPlanOrder(table.getn(preferences), 'QUORDER_JUMPTOSTEP', 0, 0)
    StoreRoundQuestionPlan()
end

local function installQuestionPlans()
    local planName = GetRoundQuestionPlanScriptName
    if type(planName) ~= 'function' or planName == M.planName then return end
    if type(CreateRoundQuestionPlan) ~= 'function' or type(AddRoundQuestionPlanOrder) ~= 'function'
       or type(StoreRoundQuestionPlan) ~= 'function' then return end
    M.planName = function(...)
        local name = planName(...)
        local flags, round = M.currentSettings()
        -- The text-only rounds' own plans (RoundPlanNonAsset, RoundPlanFinalCountdown) take any
        -- question from the file; only the text-only flag (cleared above) kept them to text. So
        -- those rounds always get the stored plan: the pack's kinds, or text as in the game.
        if textOnly[round] and not flags then flags = defaults(round) end
        if flags and (textOnly[round] or flags % GRADUAL ~= defaults(round) % GRADUAL)
           and type(IncludeScript) == 'function' then
            -- Replace only the next include, of this plan, with the stored plan.
            local includeScript = IncludeScript
            IncludeScript = function(script, ...)
                IncludeScript = includeScript
                if script == name then
                    note('plan', 'round=' .. round, 'flags=' .. tostring(flags), 'replaces=' .. tostring(name))
                    return storePlan(flags)
                end
                return includeScript(script, ...)
            end
        end
        return name
    end
    GetRoundQuestionPlanScriptName = M.planName
end

local function installAnswerBars()
    local bars = AnswerBarSupport
    if type(bars) ~= 'table' or bars.buzzRoundFixHooked then return end
    local present, pause, finish = bars.PresentAnswers, bars.PauseAnswersTeletype, bars.FinishAnswersTeletype
    if type(present) ~= 'function' or type(pause) ~= 'function' or type(finish) ~= 'function' then return end
    local revealing = false
    local function completeReveal()
        if revealing then
            revealing = false
            pause()
            finish()
        end
    end
    bars.PresentAnswers = function(time, style, ...)
        completeReveal()
        local flags, round = M.currentSettings()
        note('answers', 'round=' .. round, 'flags=' .. tostring(flags), 'time=' .. tostring(time), 'style=' .. tostring(style))
        if flags then
            local gradual = has(flags, GRADUAL)
            if gradual ~= (gradualRounds[round] == true) then
                if gradual and style == nil then
                    revealing = true
                    return present(10, 'RevealText', ...)
                elseif not gradual and style == 'RevealText' then
                    return present(0.5, nil, ...)
                end
            end
        end
        return present(time, style, ...)
    end
    for _, name in ipairs({'ShowIncorrectAnswers', 'ObscureIncorrectAnswers', 'WithdrawAnswers',
                           'WithdrawUnShuffledAnswers', 'UnshuffleAnswers'}) do
        local original = bars[name]
        if type(original) == 'function' then
            bars[name] = function(...)
                completeReveal()
                return original(...)
            end
        end
    end
    bars.buzzRoundFixHooked = true
end

function M.install()
    installPackGamePlan()
    installRoundTypes()
    installQuestionPlans()
    installAnswerBars()
    local state = table.concat({tostring(Menu and Menu.Callbacks and Menu.Callbacks.SetGameLaunch == M.launch),
        tostring(AddRoundType == M.addRoundType), tostring(GetRoundQuestionPlanScriptName == M.planName),
        tostring(type(AnswerBarSupport) == 'table' and AnswerBarSupport.buzzRoundFixHooked == true)}, ' ')
    if state ~= M.lastInstall then
        M.lastInstall = state
        note('install', 'launch/roundtypes/plans/answers hooked:', state)
    end
end
