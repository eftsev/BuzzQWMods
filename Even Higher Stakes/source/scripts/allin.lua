-- Jackpot: a rare offer to the player in last place, at most once per game.
-- Their tab shows a red Jackpot buzzer, and pressing it bets every point they
-- have. The tab then shows "Jackpot" and that amount, with a red outline.
local CHANCE = 5 -- percent of games
local ID = 'eftsev.riskier-betting'

local game  -- {last = newest question of this game, lucky = offer to come, offered = question it was made in}
local offer -- {player, device, stake, armed, taken, on = light and outline in use, dressed = own text sizes on the tab, icon and word = the buzzer, wait = ticks until the tab stands still, age}

-- The game's own picture of a shiny red buzzer on a dark blue square. It is part
-- of a file that is loaded in every game, but the round scripts have no name for
-- it. Names are only compared by checksum, and this one has the right checksum.
local PICTURE = 'ALLIN_BUZZER_Z20CO7H'
local function loadPicture()
    PackageData.NewPackage('RISKIER_BETTING')
    PackageData.AddTexture(PICTURE, 1, 1, 640, 480, PICTURE)
    PackageData.LoadPackage('RISKIER_BETTING')
    PackageData.SetPackage('BZ3_CORE') -- where the game adds its pictures
end

-- Questions only count up during a game, so a step back means a new game.
local function countQuestion()
    local at = GetCurrentRoundInGame() * 1000 + GetRoundIterationNumber()
    if not game or at < game.last or at == game.offered then
        game = {lucky = GetRandomisedIntegerRangedNoZero(100) <= CHANCE}
        game.last = at
        if game.lucky then loadPicture() end -- long before the tab needs it
    end
    game.last = at
end
Buzz.hook.after('OpenIteration', countQuestion)

-- The only useful offer: with 800 points or less, the normal top bet risks no
-- more than that and wins at least as much. A tie for last is settled by luck.
local function lastPlayer(totals)
    local low, high, last = nil, 0, {}
    for c, total in ipairs(totals) do
        if not HasContestantLeftGame(c) then
            if not low or total < low then low, last = total, {} end
            if total == low then last[#last + 1] = c end
            high = math.max(high, total)
        end
    end
    if low and low < high and low > BETS[500] then
        return last[GetRandomisedIntegerRangedNoZero(#last)]
    end
end

local function light(on)
    if offer.device < 1 then return end
    TurnOnLogicalDeviceLightSupport()
    if on then SwitchDeviceLightOn(offer.device) else SwitchDeviceLightOff(offer.device) end
    TurnOffLogicalDeviceLightSupport()
end

-- Drawing the outline on top of a tab that stands still. The canvas is 1280 x 720 with 0,0
-- in the middle. Tabs sit in fixed slots, one size for each player suite, and
-- lean a little, depending on their height on the screen.
local function scene(...) return IncludeScript('@buzz-port/scene', ID, ...) end
local function tabPlace()
    local slot = AvatarInteraction.GetCurrentRank(offer.player)
    local size, x, y = 1.17, 945, 269 + 89 * (slot - 1)
    if string.find(tostring(_UI_ScorePanel_Model), '_8_', 1, true) then
        size, x, y = 1, 978, 92.6 + 76.05 * (slot - 1)
    end
    return x - 640, y - 360, size, (y - 396) * 0.0002
end

-- The tab is 142.98 x 143.76 with 0,0 in the middle. Everything on it lies in one
-- flat scene that is fixed to the tab: it turns, moves and folds with it.
local WIDTH, HEIGHT = 142.98, 143.76
local function line(panel, y, size, text)
    AvatarCreation.SetTextOn_AvatarFace(offer.player, panel, 0, y, WIDTH, HEIGHT, size, text)
    AvatarInteraction.Show_AvatarFace(offer.player, panel)
end

-- In the picture the buzzer is small. A bigger picture would cover the edge of
-- the tab, so show only its middle. Icons and texts placed by a script lie on
-- top of the tab's own ones, the newest in front: first the buzzer, then the word.
local function placeBuzzer()
    offer.icon = Icon.PlaceResizedIconAt(1, 1, WIDTH, HEIGHT, PICTURE)
    Icon.SetIconUVs(offer.icon, 0.199, 0.187, 0.801, 0.789)
    offer.word = Text.PlaceCustomTextAt(0, 3, WIDTH, HEIGHT, 1.65, 'GeneralLarge', 'Jackpot')
    Text.SetTextHorizontalJustification('Centre', offer.word)
    Text.SetTextVerticalJustification('Centre', offer.word)
    Text.SetTextColour('White', offer.word)
end
local function showBuzzer()
    local before = Icon.GetCurrentScene2dName()
    Icon.SetCurrentScene2dName(string.format('%s_%d', _UI_Scene2D_Support, offer.player))
    placeBuzzer()
    Icon.SetCurrentScene2dName(before)
end
local function removeBuzzer()
    if offer.icon and Icon.IsIconValid(offer.icon) then Icon.RemoveIcon(offer.icon) end
    if offer.word and Text.IsTextValid(offer.word) then Text.RemoveText(offer.word) end
    offer.icon, offer.word = nil, nil
end

local function dress()
    offer.dressed = true
    showBuzzer()
    line(_UI_Panel2D_PosOrNeg, -30, 2.14, '')
    line(_UI_Panel2D_PointDiff, 35, 2.14, '')
end
-- Back to the place and the size the game gave the upper line.
local function undress(folded)
    if not (offer and offer.dressed) then return end
    offer.dressed = false
    removeBuzzer()
    line(_UI_Panel2D_PosOrNeg, -30, 2.14, '')
    if folded then AvatarInteraction.Hide_AvatarFace(offer.player, _UI_Panel2D_PosOrNeg) end
end

-- The outline of a bet, as the game lights it in blue, orange, green or yellow.
local function drawOutline(alpha)
    local x, y, size, lean = tabPlace()
    local w, h, r = 35.6 * size, 33.5 * size, 5 * size
    if not scene('begin') then return end
    local points = {}
    for corner, at in ipairs({{1,1}, {-1,1}, {-1,-1}, {1,-1}}) do
        for step = 0, 4 do
            local a = math.pi / 2 * (corner - 1 + step / 4)
            local px = at[1] * (w - r) + r * math.cos(a)
            points[#points + 1] = {x + px, y + at[2] * (h - r) + r * math.sin(a) + px * lean}
        end
    end
    for _, layer in ipairs({{0x7d0606, 5.4, 0}, {0xf2160f, 4, 0}, {0xff8d84, 1, 1.1}}) do
        local width, up = layer[2] * size, layer[3] * size
        for i, a in ipairs(points) do
            local b = points[i % #points + 1]
            -- the bright layer is the shine on the upper edge
            if up == 0 or (a[2] < y and b[2] < y and math.abs(a[2] - b[2]) < 4 * size) then
                scene('line', a[1], a[2] - up, b[1], b[2] - up, layer[1], alpha, width)
                if alpha == 255 then scene('circle', a[1], a[2] - up, width / 2, layer[1], 255, 0) end
            end
        end
    end
    scene('show')
end

local function hideOffer()
    if not (offer and offer.on) then return end
    offer.on = false
    if not offer.taken then undress() end
    pcall(scene, 'hide')
    light(false)
end

local function ticks(animation)
    local ok, seconds = pcall(function() return Animation.GetDuration(animation) end)
    if not ok or type(seconds) ~= 'number' or seconds <= 0 or seconds > 2 then seconds = 0.5 end
    return math.ceil(seconds * 10)
end

-- Ten times a second. The light flashes fast until the buzzer is pressed.
local function run()
    local mine, count = offer, 0
    local function tick()
        if offer ~= mine or not mine.on then return end
        if not playing() then hideOffer() return undress(true) end
        light(mine.taken or count % 2 == 0)
        count = count + 1
        if mine.wait > 0 then
            mine.wait = mine.wait - 1
        elseif mine.taken then
            mine.age = (mine.age or 0) + 1
            pcall(drawOutline, math.min(255, mine.age * 85))
        end
        AddFunctionToTimer(0.1, tick)
    end
    tick()
end

local function sound()
    AudioScript.PlayPreloaded('OTS_Reveal', 'SFXStereoHS')
end

-- The same tab as a normal bet, with the buzzer on it from the start.
local function makeOffer(c)
    game.lucky, game.offered = false, game.last
    offer = {player = c, stake = question.totals[c], on = true, wait = 0,
        device = GetLogicalDeviceFromSeatPosition(GetContestantSeatIndex(c))}
    local tab = AvatarInteraction
    dress()
    tab.Show_AvatarBody(c, _UI_ModelRef_ScorePanel, _UI_ScorePanel_Model)
    tab.DoAnimation(c, _UI_ModelRef_ScorePanel, _UI_ScorePanel_On)
    sound()
    run()
    Buzz.log('all-in/offer/' .. c .. '/' .. offer.stake)
end

local function allIn(c)
    return offer and offer.taken and offer.player == c
end

-- Runs every frame while bets are open, before the game looks for new bets.
Buzz.hook.before('CheckIfContestantPlacedBet', function()
    if not playing() then return end
    if not question.betting then
        question.betting = true
        if not game then countQuestion() end
        if game.lucky and Buzz.setting('all-in') and not GLOBAL_AmDoingUSVersion then
            local c = lastPlayer(question.totals)
            if c then makeOffer(c) end
        end
    end
    if not (offer and offer.on) or offer.device < 1 then return end
    if offer.taken then
        -- The bet is made: the four colours do nothing any more.
        if ContestantGaveAnswer(offer.player) then ClearContestantAnsweredState(offer.player) end
        return
    end
    if GLOBAL_contestantHasBuzzed[offer.player] or ContestantGaveAnswer(offer.player) then return end
    -- An older press is remembered until it is read. Skip that one.
    if not IsButtonPressed(offer.device - 1, 0) then
        offer.armed = true
    elseif offer.armed then
        offer.taken = true
        GLOBAL_contestantHasBuzzed[offer.player] = 2 -- no colour bet any more
        offer.wait = ticks(_UI_ScorePanel_Spin)
        removeBuzzer()
        light(true)
        UI_AvatarInterface.DoBettingFlipOver(offer.player, offer.stake) -- "Bet" and the points
        line(_UI_Panel2D_PosOrNeg, -30, 1.8, 'Jackpot')
        FloorLights.TurnOnWhiteFloorLight(offer.player)
        sound()
        Buzz.log('all-in/taken')
    end
end)

-- The engine waits for a colour from everyone. All In needs none.
Buzz.hook.after('CheckIfContestantPlacedBet', function()
    if not (offer and offer.taken) or offer.closed or not playing() then return end
    if ContestantGaveAnswer(offer.player) then return end
    for c in ipairs(question.totals) do
        if not HasContestantLeftGame(c) and not ContestantGaveAnswer(c) and not allIn(c) then return end
    end
    offer.closed = true
    if AmWaitingForJudgement() then ForceJudgementEnd() end
end)

-- The engine gives a player without a colour the lowest bet. Undo what the
-- round script noted about it, so that Buzz comments on a high bet.
Buzz.hook.after('DoPostBettingPhaseAnalysis', function()
    if not (offer and offer.taken) or not playing() then return end
    local c = offer.player
    GLOBAL_contestantHasBuzzed[c] = 2
    if ContestantGaveAnswer(c) then
        EnableContestantBetPlacedBehaviour(c)
    else
        for i = #GLOBAL_whoBetLow, 1, -1 do
            if GLOBAL_whoBetLow[i] == c then
                table.remove(GLOBAL_whoBetLow, i)
                GLOBAL_numberOfLowBets = GLOBAL_numberOfLowBets - 1
            end
        end
    end
    GLOBAL_whoBetHigh[#GLOBAL_whoBetHigh + 1] = c
    GLOBAL_numberOfHighBets = GLOBAL_numberOfHighBets + 1
    GLOBAL_allLowBets = false
end)

-- A normal bet replaces the offer: turn the tab over instead of a new entrance.
Buzz.hook.around('UI_AvatarInterface.DoBettingFlipOn', function(ctx, proceed)
    local c, bet, colour = ctx.args[1], ctx.args[2], ctx.args[3]
    if not playing() or not (offer and offer.player == c) then return proceed() end
    if offer.taken then return end
    if not offer.on then return proceed() end
    hideOffer()
    return UI_AvatarInterface.DoBettingFlipOver(c, bet, colour)
end)

-- The question starts and the game folds in all bets, a quarter of a second
-- after each other. The outline goes when it is this player's turn.
Buzz.hook.before('UI_AvatarInterface.DoBettingFlipOff', function()
    if not (offer and offer.on) then return end
    if not offer.taken then return hideOffer() end
    local mine = offer
    local turn = (AvatarInteraction.GetCurrentRank(mine.player) - 1) * 0.25
    local function leave()
        if offer == mine then hideOffer() end
    end
    if turn > 0 then AddFunctionToTimer(turn, leave) else leave() end
    AddFunctionToTimer(turn + 0.25, function()
        if offer ~= mine then return end
        AvatarInteraction.DoAnimation(mine.player, _UI_ModelRef_AvatarInfo, _UI_AvatarInfo_Bounce)
        UI_QuestionScreen.PlayAudio_PointsNotChanged()
    end)
    AddFunctionToTimer(turn + ticks(_UI_ScorePanel_Off) / 10, function()
        if offer == mine then undress(true) end -- folded, out of sight
    end)
end)
-- The game would fade out an orange light here. This bet never had one.
Buzz.hook.modifyArgs('UI_AvatarInterface.DoBettingFlipOff', function(ctx)
    if not (offer and offer.taken) or type(ctx.args[1]) ~= 'table' then return end
    local colours = {}
    for c, colour in pairs(ctx.args[1]) do
        if c ~= offer.player then colours[c] = colour end
    end
    return {colours}
end)
