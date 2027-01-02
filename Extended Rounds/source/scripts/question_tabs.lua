-- 1. Question screen layouts.
local function installQuestionTabs()
    local tabs = QuestionTabSupport
    if type(tabs) ~= 'table' or tabs.buzzEightPlayerHooked then return end
    for _, pair in ipairs({{'SetInFullMode_4UP', 'SetInFullMode_8UP'}, {'SetInClockMode_4UP', 'SetInClockMode_8UP'}}) do
        local four, wide = tabs[pair[1]], tabs[pair[2]]
        if type(four) == 'function' and type(wide) == 'function' then
            tabs[pair[1]] = function(...)
                if eightScreens() then return wide(...) end
                return four(...)
            end
        end
    end
    tabs.buzzEightPlayerHooked = true
end

-- Waits up to `seconds` for the active contestant's buzz (as PieFightWaitSecondsOrJudgementEnd).
local function buzzedWithin(seconds)
    if type(Wait) == 'table' and type(Wait.SecondsOrJudgementEnd) == 'function' then
        return Wait.SecondsOrJudgementEnd(seconds) == true
    end
    return false
end
