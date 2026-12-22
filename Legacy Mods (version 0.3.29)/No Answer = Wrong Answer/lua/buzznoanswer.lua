-- No Answer = Wrong Answer: in Over the Edge, a player who doesn't answer is treated as wrong.
-- Buzz Mod Manager installs this as Global/SCRIPTS/buzznoanswer.clu (Lua source; the game's
-- IncludeScript compiles source as well as bytecode).
--
-- Over the Edge is the game's 'Eliminator' round (eliminatorround.clu, scoring 'LivesBased').
-- Its judgement (AllowAllContestantsStillAliveToAnswerButOnlyOneIsRightAnyAnswerEndsQuestion)
-- takes the lives in the engine; then the round's script (UpdateLocalContestantStats) marks who
-- lost one this question (contestantStats[c].TakeALifeThisIteration):
--   - someone answered right: every other player loses a life, also the ones who didn't answer;
--   - nobody right, some answered wrong: only the players who answered lose a life;
--   - nobody answered: nobody loses a life (in a 1-player game, the player does).
-- With this mod, when nobody answered at all, every player still in loses a life
-- (RemoveOneLifeFromContestant) and plays the game's own wrong-answer sequence: the riser turns
-- red with the crash (ZoomToRelevantContestantAndColourRisers), rises one step
-- (AscendContestantRisersBasedOnNumberOfLives), tips when one life is left
-- (TiltNearlyEliminatedContestants), and goes back to neutral (UpdateRiserColours).
-- A player on their last life keeps it: nobody falls for not answering, the next question plays
-- (the round must have a winner). A right or a wrong answer is judged by the game as before: a
-- right answer costs everyone else a life, a wrong one only the player who gave it.
-- Those three functions decide by ContestantGaveAnswer and
-- OverTheEdgeCommentary.HasAContestantAnsweredIncorrectlyThisIteration, so while they run both
-- answer "yes" for the penalised players. Everything else (Buzz's "nobody answered" line,
-- commentary, points) is unchanged.
--
-- The mod wraps eliminatorround.clu: the wrapper runs the game's original (kept as
-- eliminatorround_noanswer.clu), includes this file once, then calls BuzzNoAnswer.install().
-- A Lua error ends the game, so every global is type-checked; when something is missing the game
-- is left unchanged.
if type(BuzzNoAnswer) == 'table' then return end
local M = {}
BuzzNoAnswer = M

M.penalised = {} -- contestant -> true, for the question being judged

local function players()
    if type(GetNumberOfContestantsCurrentlyPlayingIncludingLeftPlayers) ~= 'function' then return 0 end
    return tonumber(GetNumberOfContestantsCurrentlyPlayingIncludingLeftPlayers()) or 0
end
local function lives(c)
    return tonumber(GetContestantNumberOfLives(c)) or 0
end
local function yes(v) return v == true or v == 1 end

local function ready()
    return type(GetContestantNumberOfLives) == 'function' and type(RemoveOneLifeFromContestant) == 'function'
       and type(ContestantGaveAnswer) == 'function' and type(contestantStats) == 'table'
       and type(OverTheEdgeCommentary) == 'table'
       and type(OverTheEdgeCommentary.HasAContestantAnsweredCorrectlyThisIteration) == 'function'
       and type(OverTheEdgeCommentary.HasAContestantAnsweredIncorrectlyThisIteration) == 'function'
end

-- The players who lose a life because nobody answered this question: only when no player answered
-- at all (a right answer or a wrong one is handled by the game as before), and never a player's
-- last life (nobody falls for not answering; the next question plays, so the round keeps a winner).
function M.choose()
    M.penalised = {}
    if not ready() then return end
    if type(AmDoingSingleplayerGame) == 'function' and yes(AmDoingSingleplayerGame()) then return end
    if yes(OverTheEdgeCommentary.HasAContestantAnsweredCorrectlyThisIteration()) then return end
    if yes(OverTheEdgeCommentary.HasAContestantAnsweredIncorrectlyThisIteration()) then return end
    local chosen = {}
    for c = 1, players() do
        local stats = contestantStats[c]
        local left = type(HasContestantLeftGame) == 'function' and yes(HasContestantLeftGame(c))
        if type(stats) == 'table' and stats.AliveAtStartOfIteration == true and not left then
            if yes(ContestantGaveAnswer(c)) then return end -- someone answered: the game's rules
            if lives(c) > 1 then table.insert(chosen, c) end
        end
    end
    for _, c in ipairs(chosen) do M.penalised[c] = true end
end

function M.any()
    for _ in pairs(M.penalised) do return true end
    return false
end

-- Runs fn with ContestantGaveAnswer and HasAContestantAnsweredIncorrectlyThisIteration answering
-- "yes" for the penalised players.
function M.asWrong(fn, ...)
    if not M.any() or not ready() then return fn(...) end
    local gave, commentary = ContestantGaveAnswer, OverTheEdgeCommentary
    local wrong = commentary.HasAContestantAnsweredIncorrectlyThisIteration
    local myGave = function(c, ...)
        if M.penalised[c] then return true end
        return gave(c, ...)
    end
    local myWrong = function(...) return true end
    ContestantGaveAnswer = myGave
    commentary.HasAContestantAnsweredIncorrectlyThisIteration = myWrong
    local a, b, c = fn(...)
    if ContestantGaveAnswer == myGave then ContestantGaveAnswer = gave end
    if commentary.HasAContestantAnsweredIncorrectlyThisIteration == myWrong then
        commentary.HasAContestantAnsweredIncorrectlyThisIteration = wrong
    end
    return a, b, c
end

local function hook(name, wrapper)
    local fn = _G[name]
    if type(fn) ~= 'function' or fn == M[name] then return end
    M[name] = wrapper(fn)
    _G[name] = M[name]
end

function M.install()
    if type(_G) ~= 'table' then return end
    -- After the judgement: take the lives, then let the round mark them as wrong answers (and
    -- note who falls this question).
    hook('UpdateLocalContestantStats', function(update)
        return function(...)
            M.choose()
            for c in pairs(M.penalised) do RemoveOneLifeFromContestant(c) end
            return M.asWrong(update, ...)
        end
    end)
    -- The red riser and crash.
    hook('ZoomToRelevantContestantAndColourRisers', function(zoom)
        return function(...) return M.asWrong(zoom, ...) end
    end)
    -- Back to neutral after the question; the last use of this question's list.
    hook('UpdateRiserColours', function(colours)
        return function(...)
            local a, b, c = M.asWrong(colours, ...)
            M.penalised = {}
            return a, b, c
        end
    end)
end
