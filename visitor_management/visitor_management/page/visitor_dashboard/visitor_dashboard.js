frappe.pages['visitor-dashboard'].on_page_load = function(wrapper) {

    var page = frappe.ui.make_app_page({
        parent: wrapper,
        title: 'Visitors Inside',
        single_column: true
    });

    function loadVisitors() {
        frappe.call({
            method: "visitor_management.api.get_active_visitors",
            callback: function(r) {
                let html = "<table class='table table-bordered'>";
                html += "<tr><th>Name</th><th>Company</th><th>Check-In Time</th></tr>";

                r.message.forEach(v => {
                    html += `<tr>
                        <td>${v.visitor_name}</td>
                        <td>${v.company || "-"}</td>
                        <td>${v.check_in_time}</td>
                    </tr>`;
                });

                html += "</table>";

                page.body.html(html);
            }
        });
    }

    loadVisitors();

    // Auto refresh every 10 seconds
    setInterval(loadVisitors, 10000);
};