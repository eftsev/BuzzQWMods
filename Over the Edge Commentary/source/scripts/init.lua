-- Over the Edge Commentary: Buzz's own lines in Over the Edge with 5-8 players.
--
-- The round offers its lines with SuggestComment(id, player) and asks the engine to play one with
-- PlayCommentContext...(). In the game's comment list (COMMENTARY/comments.dat) every line of this
-- round is allowed in the 2-4 player games only (list "4,7,10"; lines that also work with 5-8 have
-- "4,5,7,8,10,11"), because the original game had no 5-8 player Over the Edge. So the engine plays
-- nothing. Here the lines the round offered are noted, and if the engine plays none, one of them is
-- played the way the round plays its own fixed lines (OpenFixedSpeech). 2-4 player games are not touched.

-- w: weight, max: times per round, as in the comment list; first: goes before the others (weight 0 there). Lines that don't hold with 5-8 players
-- are left out: 802473400 and 802473500 ("your opponent"), 802473800 (see WINNER).
local LINES = {
    -- after an answer
    ['802474400'] = {w = 40}, ['802474500'] = {w = 40},
    ['802474600'] = {w = 30, max = 3}, ['802474700'] = {w = 20, max = 2},
    ['802474800'] = {w = 30, max = 3}, ['802474900'] = {w = 20, max = 2},
    ['802475400'] = {w = 20, max = 3}, ['802475500'] = {w = 20, max = 3},
    -- as the platforms rise
    ['802473000'] = {w = 1, max = 1, first = true}, ['802473100'] = {w = 1, max = 1, first = true},
    ['802428500'] = {w = 40}, ['802475700'] = {w = 20},
    ['802433800'] = {w = 30}, ['802433900'] = {w = 30},
    ['802473900'] = {w = 10}, ['802474000'] = {w = 20}, ['802475600'] = {w = 1, max = 1, first = true},
    -- before a fall
    ['802428600'] = {w = 40}, ['802476500'] = {w = 40}, ['802476600'] = {w = 40},
    ['802433300'] = {w = 40, max = 1}, ['802433400'] = {w = 40, max = 1},
    ['802473600'] = {w = 1, first = true}, ['802473700'] = {w = 10},
    ['802475000'] = {w = 30}, ['802475100'] = {w = 30}, ['802475200'] = {w = 15}, ['802475300'] = {w = 20},
}
local WINNER = '802473800' -- "Round over, we have a winner"

local offered, used, last, active = {}, {}, nil, false

local function yes(v) return v == true or v == 1 end
local function on() return active and type(AmDoing8PlayerGame) == 'function' and yes(AmDoing8PlayerGame()) end

local function standing()
    local n = 0
    for c = 1, GetNumberOfContestantsCurrentlyPlayingIncludingLeftPlayers() do
        if (tonumber(GetContestantNumberOfLives(c)) or 0) > 0 then n = n + 1 end
    end
    return n
end

-- One of the offered lines by weight, not the one played last if there is another.
local function choose()
    local list, total = {}, 0
    for pass = 1, 3 do -- first ones, then the rest without the last one played, then any
        for _, o in ipairs(offered) do
            local line = LINES[o.id]
            if line and (used[o.id] or 0) < (line.max or 1000) and (pass == 3 or (pass == 1 and line.first) or (pass == 2 and o.id ~= last)) then
                table.insert(list, o)
                total = total + line.w
            end
        end
        if total > 0 then break end
    end
    if total == 0 then return nil end
    local r = math.random() * total
    for _, o in ipairs(list) do
        r = r - LINES[o.id].w
        if r <= 0 then return o end
    end
    return list[table.getn(list)]
end

local function say(o)
    local speech = OpenFixedSpeech(o.id, o.c)
    if speech == nil then return false end
    used[o.id], last = (used[o.id] or 0) + 1, o.id
    -- The round starts its next sound or shot right after this call, so the line is loaded first,
    -- as the round does for "no one answered".
    if type(Wait) == 'table' and type(Wait.ForSpeechLoad) == 'function' and type(StartSpeech) == 'function' then
        Wait.ForSpeechLoad(speech)
        StartSpeech(speech)
    else
        StartSpeechWhenLoaded(speech)
    end
    return true
end

local mine = {}
local function wrap(name, make)
    local fn = _G[name]
    if type(fn) ~= 'function' or mine[name] then return end -- once; another mod may wrap it after us
    mine[name] = make(fn)
    _G[name] = mine[name]
end

local function player(play, falls)
    return function(...)
        local played = play(...)
        if not on() then return played end
        if not yes(played) then
            local o = choose()
            -- Everybody else fell together.
            if falls(...) and standing() == 1 and (not o or o.id == '802473600') then o = {id = WINNER} end
            if o and say(o) then played = true end
        end
        offered = {}
        return played
    end
end

local function install()
    if type(SuggestComment) ~= 'function' or type(OpenFixedSpeech) ~= 'function'
       or type(StartSpeechWhenLoaded) ~= 'function' then return end
    offered, active = {}, true
    wrap('SuggestComment', function(suggest)
        return function(id, c, ...)
            if on() then table.insert(offered, {id = tostring(id), c = c}) end
            return suggest(id, c, ...)
        end
    end)
    wrap('PlayCommentContextAnswerReaction', function(play)
        return player(play, function() return false end)
    end)
    wrap('PlayCommentContextSpecifiedFreeContext', function(play)
        return player(play, function(context) return context == 'COMMENT_CONTEXT_FREE2' end)
    end)
end

-- One RunIteration is one question. Hooks can only be on the round's own functions: its commentary
-- helpers are loaded after hooks are put in place.
Buzz.hook.before('RunIteration', function()
    if type(OverTheEdgeCommentary) ~= 'table' or type(GetCurrentRoundName) ~= 'function'
       or string.lower(tostring(GetCurrentRoundName())) ~= 'eliminator' then return end
    if type(GetRoundIterationNumber) ~= 'function' or GetRoundIterationNumber() == 1 then used, last = {}, nil end
    install()
end)
Buzz.hook.after('RunIteration', function() active = false end)
