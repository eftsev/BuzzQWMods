-- Map throw spots without owning the game's entire positioning function.
Buzz.hook.modifyArgs('Model.SetPosition', function(ctx)
    local model, target = ctx.args[1], ctx.args[2]
    if type(target) ~= 'string' or not eight() then return end
    local _, _, digit = string.find(target, '^DUMMY_PIE_FIGHT_0(%d)$')
    local seat = tonumber(digit)
    if seat and model == 'MODEL_HOST' then M.pieSeat = seat end
    if not seat or seat <= 4 then return end
    local args = {n=ctx.args.n, unpack(ctx.args,1,ctx.args.n)}
    args[2] = 'DUMMY_PIE_FIGHT_0' .. (seat - 4)
    return args
end)
