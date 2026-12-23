-- Jackpot: a rare offer to the player in last place, once per game. Only when it
-- comes in question 1, a second one is certain in question 8.
-- Their tab shows a red Jackpot buzzer, and pressing it bets every point they
-- have. The tab then shows "Jackpot" and that amount in gold. The outline of the
-- tab is gold and shiny during the offer, and red when the bet is made.
-- The chance in percent at each question of the round. Later questions have none.
local CHANCES = {1, 3, 5, 7, 7, 5, 3, 2}
local ID = 'eftsev.riskier-betting'

local game  -- {last = newest question of this game, lucky = offer in this question, offered = question it was made in, again = a second one is to come, sure = this is the second one}
local offer -- {player, device, stake, armed, taken, on = light and outline in use, dressed = own text sizes on the tab, icon and words = what this script placed on the tab, wait = ticks until the tab stands still, age}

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
    local number = GetRoundIterationNumber()
    local at = GetCurrentRoundInGame() * 1000 + number
    if not game or at < game.last or at == game.offered then game = {} end
    if at == game.last then return end -- one roll for each question
    game.last = at
    -- A shorter round has its second Jackpot in the last question.
    game.sure = game.again and (number == 8 or IsLastRoundIteration()) or false
    game.lucky = game.sure or not game.offered and GetRandomisedIntegerRangedNoZero(100) <= (CHANCES[number] or 0)
    if game.lucky then loadPicture() end -- before the tab needs it
end
Buzz.hook.after('OpenIteration', countQuestion)

-- The only useful offer: with 800 points or less, the normal top bet risks no
-- more than that and wins at least as much. A tie for last is settled by luck.
-- The certain one always comes. A player without points then plays for 1000.
local FREE_STAKE = 1000
local function lastPlayer(totals, sure)
    local low, high, last = nil, 0, {}
    for c, total in ipairs(totals) do
        if not HasContestantLeftGame(c) then
            if not low or total < low then low, last = total, {} end
            if total == low then last[#last + 1] = c end
            high = math.max(high, total)
        end
    end
    if low and (sure or low < high and low > BETS[500]) then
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
-- top of the tab's own ones, the newest in front: first the buzzer, then the words.
local function placeBuzzer()
    offer.icon = Icon.PlaceResizedIconAt(1, 1, WIDTH, HEIGHT, PICTURE)
    Icon.SetIconUVs(offer.icon, 0.199, 0.187, 0.801, 0.789)
end
-- Texts only take the game's named colours, and none of those is gold. So a gold
-- word is a pile of copies: {x, y, colour, alpha, shimmer}. From the back: a pale
-- glow, a bronze edge below, a bright edge above, and the metal between them. The
-- copies with a shimmer change between no and that much alpha.
local GOLD_WORD = {
    {-2, -2, 'White', 0, 0.12}, {2, -2, 'White', 0, 0.12}, {-2, 2, 'White', 0, 0.12}, {2, 2, 'White', 0, 0.12},
    {0, 1.5, 'PlayerYellow', 1}, {0, 1.5, 'Orange', 0.5}, {0, 1.5, 'Black', 0.55},
    {0, -1.3, 'PlayerYellow', 1}, {0, -1.3, 'White', 0.75},
    {0, 0, 'Orange', 1}, {0, 0, 'PlayerYellow', 0.5}, {0, 0, 'MidGrey', 0.18}, {0, 0, 'White', 0.2},
    {0, 0, 'White', 0, 0.55},
}
local function placeWord(y, size, text)
    for _, copy in ipairs(GOLD_WORD) do
        local word = Text.PlaceCustomTextAt(copy[1], y + copy[2], WIDTH, HEIGHT, size, 'GeneralLarge', text)
        Text.SetTextHorizontalJustification('Centre', word)
        Text.SetTextVerticalJustification('Centre', word)
        Text.SetTextColour(copy[3], word)
        Text.SetTextAlpha(copy[4], word)
        offer.words[#offer.words + 1] = {word, copy[5]}
    end
end
local function shimmer(bright)
    for _, word in ipairs(offer.words) do
        if word[2] and Text.IsTextValid(word[1]) then Text.SetTextAlpha(word[2] * bright, word[1]) end
    end
end
local function onTab(place)
    local before = Icon.GetCurrentScene2dName()
    Icon.SetCurrentScene2dName(string.format('%s_%d', _UI_Scene2D_Support, offer.player))
    offer.words = {}
    place()
    Icon.SetCurrentScene2dName(before)
end
local function clearTab()
    if offer.icon and Icon.IsIconValid(offer.icon) then Icon.RemoveIcon(offer.icon) end
    for _, word in ipairs(offer.words or {}) do
        if Text.IsTextValid(word[1]) then Text.RemoveText(word[1]) end
    end
    offer.icon, offer.words = nil, nil
end

-- The tab's own two lines stay empty while the script's words are there.
local function emptyLines()
    line(_UI_Panel2D_PosOrNeg, -30, 2.14, '')
    line(_UI_Panel2D_PointDiff, 35, 2.14, '')
end
local function showBuzzer()
    offer.dressed = true
    onTab(function()
        placeBuzzer()
        placeWord(3, 1.65, 'Jackpot')
    end)
    emptyLines()
end
local function showBet()
    clearTab()
    onTab(function()
        placeWord(-30, 1.8, 'Jackpot')
        placeWord(35, 2.14, string.format('%d', offer.stake))
    end)
    emptyLines()
end
-- Back to the place and the size the game gave the upper line.
local function undress(folded)
    if not (offer and offer.dressed) then return end
    offer.dressed = false
    clearTab()
    line(_UI_Panel2D_PosOrNeg, -30, 2.14, '')
    if folded then AvatarInteraction.Hide_AvatarFace(offer.player, _UI_Panel2D_PosOrNeg) end
end

-- The outline of the tab, clockwise: 20 points, a quarter circle at each corner.
local function outline()
    local x, y, size, lean = tabPlace()
    local w, h, r = 35.6 * size, 33.5 * size, 5 * size
    local points = {}
    for corner, at in ipairs({{1,1}, {-1,1}, {-1,-1}, {1,-1}}) do
        for step = 0, 4 do
            local a = math.pi / 2 * (corner - 1 + step / 4)
            local px = at[1] * (w - r) + r * math.cos(a)
            points[#points + 1] = {x + px, y + at[2] * (h - r) + r * math.sin(a) + px * lean}
        end
    end
    return points, y, size
end
local function drawLayer(points, colour, alpha, width)
    for i, a in ipairs(points) do
        local b = points[i % #points + 1]
        scene('line', a[1], a[2], b[1], b[2], colour, alpha, width)
        if alpha == 255 then scene('circle', a[1], a[2], width / 2, colour, 255, 0) end
    end
end

-- As the game lights a bet in blue, orange, green or yellow.
local function drawRed(alpha)
    local points, y, size = outline()
    drawLayer(points, 0x7d0606, alpha, 5.4 * size)
    drawLayer(points, 0xf2160f, alpha, 4 * size)
    for i, a in ipairs(points) do -- the shine on the upper edge
        local b, up = points[i % #points + 1], 1.1 * size
        if a[2] < y and b[2] < y and math.abs(a[2] - b[2]) < 4 * size then
            scene('line', a[1], a[2] - up, b[1], b[2] - up, 0xff8d84, alpha, size)
        end
    end
end

-- One flat colour looks yellow. Metal goes from bronze to almost white.
local METAL = {{0x5a, 0x3e, 0x12}, {0xa8, 0x7e, 0x2a}, {0xd4, 0xaf, 0x37}, {0xf6, 0xe0, 0x94}, {0xff, 0xfd, 0xf2}}
local function metal(tone)
    tone = math.max(0, math.min(0.999, tone)) * (#METAL - 1)
    local i = math.floor(tone)
    local a, b, part = METAL[i + 1], METAL[i + 2], tone - i
    local colour = 0
    for c = 1, 3 do colour = colour * 256 + math.floor(a[c] + (b[c] - a[c]) * part) end
    return colour
end
-- The same outline in 60 equal steps, so that the light can move along it.
local STEPS = 60
local function evenly(points)
    local lengths, total, even = {}, 0, {}
    for i, a in ipairs(points) do
        local b = points[i % #points + 1]
        lengths[i] = math.sqrt((a[1] - b[1]) ^ 2 + (a[2] - b[2]) ^ 2)
        total = total + lengths[i]
    end
    local i, start = 1, 0
    for step = 0, STEPS - 1 do
        local way = total * step / STEPS
        while way > start + lengths[i] and i < #points do
            start = start + lengths[i]
            i = i + 1
        end
        local a, b, part = points[i], points[i % #points + 1], (way - start) / math.max(lengths[i], 0.001)
        even[step + 1] = {a[1] + (b[1] - a[1]) * part, a[2] + (b[2] - a[2]) * part}
    end
    return even
end
-- Soft bands of light and dark, and two bright spots that run around.
local function drawGold(alpha, turn)
    local points, _, size = outline()
    drawLayer(points, 0x3a2608, alpha, 5.6 * size)
    local even, tones = evenly(points), {}
    for i = 1, STEPS do
        local at = (i - 0.5) / STEPS
        local spot = math.abs((at - turn) * 2 % 1 - 0.5) -- 0.5 in the middle of a spot
        tones[i] = 0.42 + 0.22 * math.cos(2 * math.pi * (3 * at + turn)) + 0.6 * math.max(0, (spot - 0.36) / 0.14)
    end
    for i, a in ipairs(even) do
        local b, colour = even[i % STEPS + 1], metal(tones[i])
        scene('line', a[1], a[2], b[1], b[2], colour, alpha, 4 * size)
        if alpha == 255 then scene('circle', a[1], a[2], 2 * size, colour, 255, 0) end
    end
    for i, a in ipairs(even) do -- a brighter middle makes it round
        local b = even[i % STEPS + 1]
        scene('line', a[1], a[2] - 0.5 * size, b[1], b[2] - 0.5 * size, metal(tones[i] + 0.22), alpha, 1.5 * size)
    end
end

-- Small stars that light up and go out again, three at a time, each time at
-- another place on the edge or on the words.
local PLACES = {{-1, -0.8}, {0.62, -0.3}, {0.55, 1}, {-0.45, -1}, {1, -0.45}, {-0.62, 0.3}, {-1, 0.55}, {0.85, -1}, {0.2, 0.45}, {1, 0.75}, {-0.6, 1}}
local function drawStars(step)
    local x, y, size, lean = tabPlace()
    for slot = 0, 2 do
        local time = step / 36 + slot / 3
        local round = math.floor(time)
        local place = PLACES[(round * 3 + slot * 4) % #PLACES + 1]
        local power = math.sin(math.pi * (time - round))
        local px, r = place[1] * 35.6 * size, 8 * size * power
        local cx, cy, thin = x + px, y + place[2] * 33.5 * size + px * lean, 0.9 * size * power
        local alpha = math.floor(255 * power)
        if r > 1 then
            scene('circle', cx, cy, r * 0.42, 0xfff3c4, math.floor(alpha * 0.22), 0)
            scene('triangle', cx - r, cy, cx, cy - thin, cx, cy + thin, 0xffffff, alpha)
            scene('triangle', cx + r, cy, cx, cy + thin, cx, cy - thin, 0xffffff, alpha)
            scene('triangle', cx, cy - r, cx + thin, cy, cx - thin, cy, 0xffffff, alpha)
            scene('triangle', cx, cy + r, cx - thin, cy, cx + thin, cy, 0xffffff, alpha)
        end
    end
end
local function drawFrame(taken, frame)
    if not scene('begin') then return end
    local alpha = math.min(255, frame * 32)
    if taken then drawRed(alpha) else drawGold(alpha, frame / 90 % 1) end
    if frame > 8 then drawStars(frame - 8) end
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
        end
        AddFunctionToTimer(0.1, tick)
    end
    tick()
end

-- The golden words shimmer softly, once in two seconds, and the buzzer stays as it
-- is: when it goes dark and bright again, it looks like an eye. The outline is
-- drawn while the tab stands still. Small steps, so that everything is smooth.
local function shine()
    local mine, step, frame, taken = offer, 0, 0, nil
    local function draw()
        if offer ~= mine or not mine.on or not mine.words then return end
        shimmer(0.5 + 0.5 * math.cos(math.pi * step / 30))
        step = step + 1
        if taken ~= mine.taken then frame, taken = 0, mine.taken end
        if mine.wait == 0 then
            frame = frame + 1
            pcall(drawFrame, taken, frame)
        end
        AddFunctionToTimer(1 / 30, draw)
    end
    draw()
end

local function sound()
    AudioScript.PlayPreloaded('OTS_Reveal', 'SFXStereoHS')
end

-- The same tab as a normal bet, with the buzzer on it from the start.
local function makeOffer(c)
    game.lucky, game.offered = false, game.last
    game.again = game.last % 1000 == 1
    offer = {player = c, stake = question.totals[c] > 0 and question.totals[c] or FREE_STAKE, on = true, wait = ticks(_UI_ScorePanel_On),
        device = GetLogicalDeviceFromSeatPosition(GetContestantSeatIndex(c))}
    local tab = AvatarInteraction
    showBuzzer()
    tab.Show_AvatarBody(c, _UI_ModelRef_ScorePanel, _UI_ScorePanel_Model)
    tab.DoAnimation(c, _UI_ModelRef_ScorePanel, _UI_ScorePanel_On)
    sound()
    run()
    shine()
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
            local c = lastPlayer(question.totals, game.sure)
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
        pcall(scene, 'hide') -- the gold outline
        light(true)
        UI_AvatarInterface.DoBettingFlipOver(offer.player, offer.stake) -- "Bet" and the points
        showBet() -- instead of those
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
