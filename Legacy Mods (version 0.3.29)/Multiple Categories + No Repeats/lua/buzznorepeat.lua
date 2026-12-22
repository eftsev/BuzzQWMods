-- Multiple Categories + No Repeats: a question at most once per game.
-- Buzz Mod Manager installs this as Global/SCRIPTS/buzznorepeat.clu (Lua source; the game's
-- IncludeScript compiles source as well as bytecode).
--
-- Question Studio can put one question in several categories; the pack then holds a copy in each
-- category's question file, and every copy has the same narration number. The game only avoids
-- repeats within one question file, so once both categories are played the copy could be asked
-- again. Every round sets its question through SetQuestionForCurrentIteration
-- (QuizSupportCode_Rounds). The wrapper checks whether the narration number
-- (GetCurrentQuestionSpeechId) was already asked in this game; if so it draws again with the
-- round's own SetQuestionIntoCacheForCurrentIteration, keeping only a question of the same
-- resource type (the presentation was chosen for that type), at most twelve times.
-- PrepareForAndStartGame and PrepareForAndEndGame (QuizSupportCode_StartEnd) clear the list.
--
-- The mod wraps both scripts: each wrapper runs the game's original (kept as
-- <name>_norepeat.clu), includes this file once, then calls BuzzNoRepeat.install().
-- A Lua error ends the game, so every global is type-checked; when something is missing the game
-- is left unchanged. Same logic as the VOICE build's port policy (frontend_policy.cpp,
-- BUZZ_ONCE_PER_GAME), with the list kept in Lua instead of the host.
if type(BuzzNoRepeat) == 'table' then return end
local M = { asked = {} }
BuzzNoRepeat = M

local function reset()
    M.asked = {}
    M.lastId = nil
    M.lastIteration = nil
end

function M.install()
    if type(PrepareForAndStartGame) == 'function' and PrepareForAndStartGame ~= M.start then
        local original = PrepareForAndStartGame
        M.start = function(...)
            reset()
            return original(...)
        end
        PrepareForAndStartGame = M.start
    end
    if type(PrepareForAndEndGame) == 'function' and PrepareForAndEndGame ~= M.finish then
        local original = PrepareForAndEndGame
        M.finish = function(...)
            reset()
            return original(...)
        end
        PrepareForAndEndGame = M.finish
    end
    local setCurrent = SetQuestionForCurrentIteration
    local draw = SetQuestionIntoCacheForCurrentIteration
    local speechId = GetCurrentQuestionSpeechId
    local resourceType = GetCachedQuestionResourceType
    if type(setCurrent) ~= 'function' or setCurrent == M.wrapper or type(draw) ~= 'function'
       or type(speechId) ~= 'function' or type(resourceType) ~= 'function' then return end
    -- A new definition: a round loaded the script again, so its iteration count starts over.
    M.lastId = nil
    M.lastIteration = nil
    local function iteration()
        if type(GetRoundIterationNumber) ~= 'function' then return nil end
        return GetRoundIterationNumber()
    end
    -- True when the current question was not asked before in this game.
    local function fresh()
        local id = speechId()
        if type(id) ~= 'number' or id <= 0 then return true end
        -- Questions without narration share one silent clip, numbered pack * 100000.
        if id % 100000 == 0 then return true end
        local step = iteration()
        -- The same question set again in the same iteration.
        if M.lastId == id and M.lastIteration == step then return true end
        if M.asked[id] then return false end
        M.asked[id] = true
        M.lastId = id
        M.lastIteration = step
        return true
    end
    M.wrapper = function(...)
        local kind = resourceType()
        setCurrent(...)
        if fresh() then return end
        for attempt = 1, 12 do
            draw()
            if resourceType() == kind then
                if type(SetupCachedQuestionAnswerOrder) == 'function' then SetupCachedQuestionAnswerOrder() end
                setCurrent(...)
                if fresh() then return end
            end
        end
    end
    SetQuestionForCurrentIteration = M.wrapper
end
